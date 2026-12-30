using System;
using System.Buffers;
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Threading;
using Godot;
using FileAccess = Godot.FileAccess;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

public sealed partial class StructureStreamer : Node3D
{
    private enum Kind
    {
        Cell,
        Block,
    }

    private enum VisibilityGroup : byte
    {
        CellBuilding,
        CellNetwork,
        BlockBuilding,
        BlockNetwork,
    }

    private enum OpaqueMaterialKind : byte
    {
        None,
        Instanced,
        Baked,
        Block,
        NetworkRoad,
        NetworkBridge,
    }

    private struct TrackedGeometry
    {
        public GeometryInstance3D Instance;
        public VisibilityGroup Group;
        public float RangeSizeMeters;
        public float BeginHalfDiagMeters;
        public double CenterEast;
        public double CenterNorth;
        public float OpaqueHalfDiagMeters;
        public PaletteSet? Palette;
        public OpaqueMaterialKind OpaqueKind;
        public bool IsOpaque;

        public TrackedGeometry(
            GeometryInstance3D instance,
            VisibilityGroup group,
            float rangeSizeMeters,
            float beginHalfDiagMeters,
            double centerEast,
            double centerNorth,
            float opaqueHalfDiagMeters,
            PaletteSet? palette,
            OpaqueMaterialKind opaqueKind,
            bool isOpaque)
        {
            Instance = instance;
            Group = group;
            RangeSizeMeters = rangeSizeMeters;
            BeginHalfDiagMeters = beginHalfDiagMeters;
            CenterEast = centerEast;
            CenterNorth = centerNorth;
            OpaqueHalfDiagMeters = opaqueHalfDiagMeters;
            Palette = palette;
            OpaqueKind = opaqueKind;
            IsOpaque = isOpaque;
        }
    }

    private sealed class BoundedPool<T> where T : class
    {
        private readonly ConcurrentBag<T> _bag = new();
        private int _count;
        private readonly int _maxCount;

        public BoundedPool(int maxCount) => _maxCount = maxCount;

        public bool TryRent(out T? item)
        {
            if (_bag.TryTake(out item))
            {
                Interlocked.Decrement(ref _count);
                return true;
            }

            item = null;
            return false;
        }

        public void Return(T item)
        {
            if (Volatile.Read(ref _count) >= _maxCount)
            {
                return;
            }

            if (Interlocked.Increment(ref _count) <= _maxCount)
            {
                _bag.Add(item);
            }
            else
            {
                Interlocked.Decrement(ref _count);
            }
        }

        public void Clear()
        {
            while (_bag.TryTake(out _))
            {
                Interlocked.Decrement(ref _count);
            }
        }
    }

    private sealed class Manifest
    {
        public int Version { get; set; }
        public double CellSizeMeters { get; set; }
        public double BlockSizeMeters { get; set; }
        public string Palette { get; set; } = "normandy";

        /// <summary>Region ids before (and including) this one, priority order.</summary>
        public List<string> Registry { get; set; } = new();
        /// <summary>"bounds" (absent in older manifests) or "extracts".</summary>
        public string Ownership { get; set; } = "bounds";
        public string? Era { get; set; }
        public int Year { get; set; }
        public StructureObstacleField.ManifestSources? Sources { get; set; }
        public List<Entry> Cells { get; set; } = new();
        public List<Entry> Blocks { get; set; } = new();
    }

    private sealed class Entry
    {
        public int X { get; set; }
        public int Y { get; set; }
        public string File { get; set; } = "";
        public int Records { get; set; }
        public int Meshes { get; set; }
        public int Lines { get; set; }
        public long Bytes { get; set; }

        /// <summary>Bundle that owns this cell/block (spec 0010 P7).</summary>
        [JsonIgnore]
        public Region Region { get; set; } = null!;
    }

    /// <summary>A bundle directory with a valid manifest and its resolved palette.</summary>
    private sealed class Region
    {
        public required string Id { get; init; }
        public required string Directory { get; init; }
        public required Manifest Manifest { get; init; }
        public required PaletteSet Palette { get; init; }
        public int Cells;
        public int Blocks;
    }

    /// <summary>One palette's data, lookup tables and shared materials.</summary>
    /// <summary>
    /// Switches the LOD debug tint on every structure material at runtime (the
    /// <c>--lod-pair</c> review capture; spec 0009 "Level of detail").
    /// </summary>
    public void SetLodDebug(bool enabled)
    {
        foreach (PaletteSet palette in _palettes.Values)
        {
            palette.InstancedMaterial?.SetShaderParameter("lod_debug", enabled);
            palette.InstancedMaterialOpaque?.SetShaderParameter("lod_debug", enabled);
            palette.DamagedInstancedMaterial?.SetShaderParameter("lod_debug", enabled);
            palette.FurnitureMaterial?.SetShaderParameter("lod_debug", enabled);
            palette.BakedMaterial?.SetShaderParameter("lod_debug", enabled);
            palette.BakedMaterialOpaque?.SetShaderParameter("lod_debug", enabled);
            palette.BlockMaterialOpaque?.SetShaderParameter("lod_debug", enabled);
            palette.BakedDoubleSidedMaterial?.SetShaderParameter("lod_debug", enabled);
        }
    }

    private sealed class PaletteSet
    {
        public required string Name { get; init; }
        public Palette Data { get; set; } = new();
        public BuildingKitProfile Kit { get; set; } = BuildingKitProfile.Default;
        public int[] WallMaterialTable { get; set; } = new int[16];
        public int[] RoofMaterialTable { get; set; } = new int[16];
        public int[] FlatRoofIndices { get; set; } = { 0 };
        public int[] PitchedRoofIndices { get; set; } = { 0 };
        public int[][] WallIndex { get; set; } = Array.Empty<int[]>();
        public int[][] RoofIndex { get; set; } = Array.Empty<int[]>();
        public int[] Style { get; set; } = Array.Empty<int>();
        public ShaderMaterial InstancedMaterial { get; set; } = null!;
        public ShaderMaterial InstancedMaterialOpaque { get; set; } = null!;
        public ShaderMaterial DamagedInstancedMaterial { get; set; } = null!;
        public ShaderMaterial FurnitureMaterial { get; set; } = null!;
        public ShaderMaterial BakedMaterial { get; set; } = null!;
        public ShaderMaterial BakedMaterialOpaque { get; set; } = null!;
        public ShaderMaterial BlockMaterialOpaque { get; set; } = null!;
        public ShaderMaterial BakedDoubleSidedMaterial { get; set; } = null!;
    }

    /// <summary>Manifest data read before the palette and region objects exist.</summary>
    private readonly record struct Bundle(string Id, string Directory, Manifest Manifest);

    /// <summary>`structures/landmarks.json` (spec 0009 steps 13a/13b).</summary>
    private sealed class LandmarkFile
    {
        public int Version { get; set; }
        public List<LandmarkEntry> Landmarks { get; set; } = new();
    }

    private sealed class LandmarkEntry
    {
        [JsonPropertyName("key")]
        public ulong Key { get; set; }

        [JsonPropertyName("id")]
        public string Id { get; set; } = "";

        [JsonPropertyName("name")]
        public string Name { get; set; } = "";

        [JsonPropertyName("kind")]
        public string Kind { get; set; } = "";

        [JsonPropertyName("model")]
        public LandmarkModel? Model { get; set; }

        /// <summary>Authored-model ground fitting opt-in (spec 0010 Belarus round 3).</summary>
        [JsonPropertyName("ground_fit")]
        public string? GroundFit { get; set; }

        [JsonPropertyName("style")]
        public string Style { get; set; } = "";

        [JsonPropertyName("height_m")]
        public float HeightMeters { get; set; }

        [JsonPropertyName("west_towers_m")]
        public float? WestTowersMeters { get; set; }

        [JsonPropertyName("crossing_m")]
        public float? CrossingMeters { get; set; }

        [JsonPropertyName("crossing_spire")]
        public bool? CrossingSpire { get; set; }

        [JsonPropertyName("west_spire")]
        public bool? WestSpire { get; set; }

        [JsonPropertyName("west_tower_side")]
        public string? WestTowerSide { get; set; }

        [JsonPropertyName("crossing_dome")]
        public bool? CrossingDome { get; set; }

        [JsonPropertyName("keep_m")]
        public float? KeepMeters { get; set; }

        [JsonPropertyName("chimney_m")]
        public float? ChimneyMeters { get; set; }

        [JsonPropertyName("width_m")]
        public float? WidthMeters { get; set; }

        [JsonPropertyName("shaft_m")]
        public float? ShaftMeters { get; set; }

        [JsonPropertyName("top")]
        public string? Top { get; set; }

        [JsonPropertyName("towers_m")]
        public float? TowersMeters { get; set; }

        [JsonPropertyName("ring")]
        public float[][] Ring { get; set; } = Array.Empty<float[]>();

        [JsonPropertyName("centre")]
        public float[] Centre { get; set; } = Array.Empty<float>();

        [JsonPropertyName("params")]
        public LandmarkParams? Params { get; set; }
    }

    /// <summary>Per-kind recipe parameters (spec 0009 step 13c).</summary>
    private sealed class LandmarkModel
    {
        [JsonPropertyName("id")]
        public string Id { get; set; } = "";

        [JsonPropertyName("heading_deg")]
        public float Heading { get; set; }

        [JsonPropertyName("size_m")]
        public float[] Size { get; set; } = Array.Empty<float>();

        [JsonPropertyName("offset_m")]
        public float[] Offset { get; set; } = Array.Empty<float>();
    }

    private sealed class LandmarkParams
    {
        [JsonPropertyName("chimneys")]
        public int? Chimneys { get; set; }

        [JsonPropertyName("upstream_deg")]
        public float? UpstreamDeg { get; set; }

        [JsonPropertyName("spans")]
        public int? Spans { get; set; }

        [JsonPropertyName("towers")]
        public int? Towers { get; set; }

        [JsonPropertyName("roof_m")]
        public float? RoofMeters { get; set; }

        [JsonPropertyName("bays")]
        public int? Bays { get; set; }

        [JsonPropertyName("water_deg")]
        public float? WaterDeg { get; set; }
    }

    /// <summary>One resolved landmark and its resident near/far meshes.</summary>
    private sealed class Landmark
    {
        public ulong Key { get; init; }
        public string Id { get; init; } = "";
        public string Kind { get; init; } = "";
        public LandmarkModel? Model { get; init; }
        /// <summary>"" (single-contact placement) or "max_skirt" (spec 0010 Belarus round 3).</summary>
        public string GroundFit { get; init; } = "";
        public double BuildRadius => Model is null ? LandmarkBuildRadius : LandmarkFarRange;
        public string Style { get; init; } = "";
        public float Height { get; init; }
        public float? WestTowersMeters { get; init; }
        public float? CrossingMeters { get; init; }
        public bool CrossingSpire { get; init; } = true;
        public bool WestSpire { get; init; } = true;
        public string WestTowerSide { get; init; } = "both";
        public bool CrossingDome { get; init; }
        public float? KeepMeters { get; init; }
        public float? ChimneyMeters { get; init; }
        public float? WidthMeters { get; init; }
        public float? ShaftMeters { get; init; }
        public string Top { get; init; } = "spire";
        public float? UpstreamDegrees { get; init; }
        public int Spans { get; init; } = 1;
        public int Towers { get; init; }
        public float? TowerMeters { get; init; }
        public float? RoofMeters { get; init; }
        public int Bays { get; init; }
        public float? WaterDegrees { get; init; }
        public Vector2 Centre { get; init; }
        public Vector2[] Ring { get; init; } = Array.Empty<Vector2>();   // relative
        public int Chimneys { get; init; } = 2;
        public PaletteSet Palette { get; init; } = null!;
        public Node3D? Node;
        public MeshInstance3D? Near;
        public MeshInstance3D? Mid;
        public MeshInstance3D? NearDeck;
        public MeshInstance3D? Coarse;
        public MeshInstance3D? CoarseDeck;
        public bool Queued;
        public bool Built;
        public bool HasSilhouette;
        public string? RequestedPath;
        public LandmarkVisualMode RequestedVisualMode;
        public PackedScene? LoadedScene;
        public bool LoadInProgress;
        public bool LoadReady;
        public bool TerrainWarmQueued;
        public bool TerrainWarmed;
        public DamageStage AppliedStage;
        public byte AppliedScorch;
        public byte AppliedBreach;
        public uint AppliedSegmentedRev;
        public int GeometryInstances;
        public long Triangles;
        public long Bytes;
    }

    private sealed class Palette
    {
        public string? Kit { get; set; }
        public float[][] Walls { get; set; } = Array.Empty<float[]>();
        public float[][] Roofs { get; set; } = Array.Empty<float[]>();
        public int[]? WallMaterials { get; set; }
        public int[]? RoofMaterials { get; set; }
        public Dictionary<string, ArchetypePalette> Archetypes { get; set; } = new();
        public BlockPalette Blocks { get; set; } = new();
    }

    private sealed class ArchetypePalette
    {
        public int[] Walls { get; set; } = { 0 };
        public int[] Roofs { get; set; } = { 0 };
        public int Style { get; set; }
    }

    private sealed class BlockPalette
    {
        public int Wall { get; set; }
        public int Roof { get; set; }
    }

    private readonly record struct Request(Kind Kind, int X, int Y, string Path,
        PaletteSet? Palette = null, Landmark? WarmLandmark = null);

    private sealed class Decoded
    {
        public double LoadMilliseconds;
        public required Request Request { get; init; }
        public StructureCell.Data? Data { get; init; }
        public int[] RoofStart { get; init; } = Array.Empty<int>();   // per roof, into Data.Records
        public int[] RoofCount { get; init; } = Array.Empty<int>();
        public float[][] Buffers { get; init; } = Array.Empty<float[]>();
        public List<Vector3> Vertices { get; init; } = new();
        public List<Vector2> Uv { get; init; } = new();
        public List<Vector2> Uv2 { get; init; } = new();
        public List<Color> Colors { get; init; } = new();
        public NetMesh Roads { get; init; } = new();
        public NetMesh Bridges { get; init; } = new();
        // Blocks: sized but empty quadrant meshes for prisms and bridges, and the finished roads.
        public NetMesh?[]? BlockQuadrants { get; init; }
        public NetMesh?[]? BridgeQuadrants { get; init; }
        public NetMesh?[]? RoadQuadrants { get; init; }
        public float[]? RoadQuadMinX { get; init; }
        public float[]? RoadQuadMaxX { get; init; }
        public float[]? RoadQuadMinZ { get; init; }
        public float[]? RoadQuadMaxZ { get; init; }
        public ResidentRecordRef[]? RawRecords { get; init; }
        public bool[]? RecordInWater { get; set; }
        public bool[]? MeshInWater { get; set; }
        public RecordClusterInfo[]? ClusterInfo { get; set; }
        public List<RoofFurniturePlacement>? Furniture { get; set; }
        public float[]?[]? FurnitureBuffers { get; init; }
        public int[]?[]? FurnitureParentRecords { get; init; }
        public RoadsideBlockData? RoadsideBlock { get; init; }
        public RoadsideExclusionIndex? RoadsideCell { get; init; }
        public NetworkPolishPlan? Polish { get; init; }
        public byte[]? GroundMaskMips { get; set; }
        public string? Error { get; init; }
    }

    /// <summary>Main-thread finishing state for one decoded cell.</summary>
    private sealed class Job
    {
        public double MainMilliseconds;
        public required Decoded Decoded { get; init; }
        public required long Key { get; init; }
        public float[][] Buffers = Array.Empty<float[]>();
        public int[] Filled = Array.Empty<int>();
        public int RecordIndex;
        public int MeshIndex;
        public List<Vector3> Vertices = new();
        public List<Vector2> Uv = new();
        public List<Vector2> Uv2 = new();
        public List<Color> Colors = new();
        public int LineIndex;
        public NetMesh Roads = new();
        public NetMesh Bridges = new();
        public List<Action>? CommitSteps;
        public int CommitIndex;
        public Node3D? Node;
        public int Instances;
        public int GeometryInstances;
        public long TrianglesInstanced;
        public long TrianglesBaked;
        public long TrianglesNetwork;
        public long Bytes;
        public uint InitialRevision;
        public RazedSectorMask InitialRazedMask;
        public bool InitialHasDamage;
        public ResidentRecordRef[]? RawRecords;
        public int RawRecordWrite;
        public List<ResidentExtrudedSlice>? ExtrudedSlices;
        public MultiMeshInstance3D?[]? RoofInstances;
        public MultiMeshInstance3D?[]? CellRoofInstances;
        public Aabb[]? CellRoofAabbs;
        public float[]?[]? FurnitureBuffers;
        public int[]? FurnitureFilled;
        public int[]?[]? FurnitureParentRecords;
        public MultiMeshInstance3D?[]? FurnitureInstances;
        public int FurnitureCursor;
        public bool StartedNear;
        public List<MeshInstance3D>? ExtrudedInstances;
        public List<InitialOverlayItem>[]? InitialOverlays;
        public List<(bool IsExtruded, int ItemIndex, DamageStage Stage, byte Scorch, DamagedMeshKind Kind, int OverlaySlot)>? InitialStates;
        public DamageOverlayLayer?[]? InitialOverlayLayers;
        public List<BlockTowerRef>? BlockTowers;
        public List<MeshInstance3D>? BlockMeshInstances;
        public NetMesh?[]? BlockQuadrants;
        public float[]? BlockQuadMinX;
        public float[]? BlockQuadMaxX;
        public float[]? BlockQuadMinZ;
        public float[]? BlockQuadMaxZ;
        public NetMesh?[]? RoadQuadrants;
        public float[]? RoadQuadMinX;
        public float[]? RoadQuadMaxX;
        public float[]? RoadQuadMinZ;
        public float[]? RoadQuadMaxZ;
        public NetMesh?[]? BridgeQuadrants;
        public float[]? BridgeQuadMinX;
        public float[]? BridgeQuadMaxX;
        public float[]? BridgeQuadMinZ;
        public float[]? BridgeQuadMaxZ;
        public int BridgeQuadVertexCursor;
        public List<NetMesh>? QuadrantMeshes;
        public Vector4 CommitFade;
        public float CommitRangeEnd;
        public HashSet<ulong>? BridgeIds;
        public Dictionary<List<Vector3>, ImmediateSurfaceData[]>? PrebuiltSurfaces;
        public readonly List<TrackedGeometry> TrackedGeometries = new();
    }

    private sealed class ImmediateSurfaceData
    {
        public required int VertexCount { get; init; }
        public required Aabb Bounds { get; init; }
        public required byte[] VertexBytes { get; init; }
        public required byte[] AttributeBytes { get; init; }
    }

    private sealed class Resident
    {
        public required Node3D Node { get; init; }
        public required Kind Kind { get; init; }
        public required Vector2 Centre { get; init; }   // east/north of the cell centre
        public int Instances;
        public int GeometryInstances;
        public long TrianglesInstanced;
        public long TrianglesBaked;
        public long TrianglesNetwork;
        public long Bytes;
        public bool Shadows;
        public bool NearDetailActive;
        public List<ResidentCellRoof>?[]? CellRoofInstances;
        public List<ResidentFurnitureBatch>? FurnitureBatches;
        public List<CellGeometryBatch>? Batches;
        public List<BlockGeometryBatch>? BlockBatches;
        public HashSet<ulong>? BridgeIds;
        public readonly List<TrackedGeometry> TrackedGeometries = new();
    }

    private readonly record struct ResidentCellRoof(
        MultiMeshInstance3D Instance,
        float[] Buffer,
        int Count,
        Aabb Bounds);

    private sealed class ResidentFurnitureBatch
    {
        public required PaletteSet Palette { get; init; }
        public required float[]?[] Buffers { get; init; }
        public required int[] Counts { get; init; }
        public required MultiMeshInstance3D?[] Instances { get; init; }
    }

    private sealed class BlockTowerRef
    {
        public ulong CanonicalId;
        public byte Roof;
        public int Slot;
        public float EastInBlockM;
        public float NorthInBlockM;
        public bool Hidden;
    }

    private sealed class BlockGeometryBatch
    {
        public required int BlockX { get; init; }
        public required int BlockY { get; init; }
        public required PaletteSet Palette { get; init; }
        public required MultiMeshInstance3D?[] RoofInstances { get; init; }
        public required float[][] RoofBuffers { get; init; }
        public required List<MeshInstance3D> BlockMeshInstances { get; init; }
        public required List<BlockTowerRef> Towers { get; init; }
        public byte[]? MaskBytes;
        public Image? MaskImage;
        public ImageTexture? MaskTexture;
        public ShaderMaterial? DamagedMaterial;
        public bool HasMaskApplied;
        public uint AppliedSummaryRev;
    }

    private readonly record struct OverlayBackRef(bool IsExtruded, int Index);

    private sealed class DamageOverlayLayer
    {
        public required MultiMesh MultiMesh { get; init; }
        public required Rid MultiMeshRid { get; init; }
        public required MultiMeshInstance3D Instance { get; init; }
        public float[] Buffer = Array.Empty<float>();
        public OverlayBackRef[] Refs = Array.Empty<OverlayBackRef>();
        public int Capacity;
        public int Count;
        public bool Dirty;
    }

    private sealed class CellGeometryBatch
    {
        public required int CellX { get; init; }
        public required int CellY { get; init; }
        public required PaletteSet Palette { get; init; }
        public required Vector4 Fade { get; set; }
        public required float RangeEnd { get; set; }
        public required MultiMeshInstance3D?[] RoofInstances { get; init; }
        public required float[][] RoofBuffers { get; init; }
        public required int[] RoofCounts { get; init; }
        public MultiMeshInstance3D?[]? FurnitureInstances { get; init; }
        public float[]?[]? FurnitureBuffers { get; init; }
        public int[]?[]? FurnitureParentRecords { get; init; }
        public required ResidentRecordRef[] RawRecords { get; init; }
        public required MeshInstance3D[] ExtrudedInstances { get; init; }
        public required List<Vector2>? ExtrudedUv { get; set; }
        public required List<Vector2>? ExtrudedUv2 { get; set; }
        public required List<Color>? ExtrudedColors { get; set; }
        public required ResidentExtrudedSlice[] ExtrudedSlices { get; init; }
        public StructureCellDamageIndex? DamageIndex;
        public readonly DamageOverlayLayer?[] Overlays = new DamageOverlayLayer?[4];
        public uint AppliedRevision;
        public RazedSectorMask AppliedRazedMask;
        public int DirtyRazedPos;
        public int DirtyRazedRecordCursor;
        public int DirtyRazedExtrudedCursor;
        public int DirtyWireCursor;
    }

    private readonly record struct InitialOverlayItem(
        DamagedMeshKind Kind,
        Transform3D Transform,
        Color Colour,
        float Scorch,
        bool IsExtruded,
        int ItemIndex);

    /// <summary>
    /// Reusable, thread-isolated snapshot of resident roadside exclusion indices so
    /// <see cref="ForestStreamer"/> can filter roadside tree candidates on a worker thread.
    /// </summary>
    internal sealed class RoadsideExclusionSnapshot
    {
        private readonly Dictionary<long, List<RoadsideExclusionIndex>> _cells = new();
        private readonly Dictionary<long, List<RoadsideBlockData>> _blocks = new();
        private readonly Stack<List<RoadsideExclusionIndex>> _cellListPool = new();
        private readonly Stack<List<RoadsideBlockData>> _blockListPool = new();
        private double _cellSize;
        private double _blockSize;

        internal void CopyFrom(
            double cellSize,
            Dictionary<long, List<RoadsideExclusionIndex>> cells,
            double blockSize,
            Dictionary<long, List<RoadsideBlockData>> blocks)
        {
            foreach (List<RoadsideExclusionIndex> list in _cells.Values)
            {
                list.Clear();
                _cellListPool.Push(list);
            }
            _cells.Clear();

            foreach (List<RoadsideBlockData> list in _blocks.Values)
            {
                list.Clear();
                _blockListPool.Push(list);
            }
            _blocks.Clear();

            _cellSize = cellSize;
            _blockSize = blockSize;

            foreach ((long key, List<RoadsideExclusionIndex> src) in cells)
            {
                List<RoadsideExclusionIndex> dst = _cellListPool.Count > 0
                    ? _cellListPool.Pop()
                    : new List<RoadsideExclusionIndex>(src.Count);
                for (int i = 0; i < src.Count; i++)
                {
                    dst.Add(src[i]);
                }
                _cells.Add(key, dst);
            }

            foreach ((long key, List<RoadsideBlockData> src) in blocks)
            {
                List<RoadsideBlockData> dst = _blockListPool.Count > 0
                    ? _blockListPool.Pop()
                    : new List<RoadsideBlockData>(src.Count);
                for (int i = 0; i < src.Count; i++)
                {
                    dst.Add(src[i]);
                }
                _blocks.Add(key, dst);
            }
        }

        internal bool IsBlocked(double east, double north) =>
            IsBlockedInTables(east, north, _cellSize, _cells, _blockSize, _blocks);
    }

    internal readonly record struct DestructionRenderDiagnostics(
        int ResidentCellsWithOverlays,
        int OverlayInstanceCount,
        int ResidentBlocksWithMask,
        int BuiltDamagedLandmarks,
        int DirtyCellQueue,
        int DirtyBlockQueue);

}
