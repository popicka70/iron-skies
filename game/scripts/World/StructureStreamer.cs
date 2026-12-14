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

/// <summary>
/// Streams world structures (spec 0009, ADR-0011): 2 km instance cells (L0/L1) and
/// 8 km merged block cells (L2) around the focus. Files are read and decoded on a
/// worker thread; the main thread samples terrain height for each footprint and
/// fills MultiMesh buffers within a per-frame budget, then commits one node per
/// cell. Distance bands cross-fade per pixel in <c>structure.gdshader</c>.
/// </summary>
public sealed partial class StructureStreamer : Node3D
{
    /// <summary>
    /// Visibility layer (user layer 17) of the instanced building cells (L0/L1, out to the 4-6 km
    /// hand-over), their road/rail networks and the damage overlays. Every default camera draws
    /// it; the Spitfire rear-view mirror draws it too unless <c>--mirror-exp no-structures</c>.
    /// </summary>
    public const uint VisualLayer = 1u << 16;

    /// <summary>
    /// Visibility layer (user layer 18) of the merged L2 block cells (buildings and the far-band
    /// networks from the 4-6 km hand-over to ~22 km). Every default camera draws it; the Spitfire
    /// rear-view mirror leaves it out by default (spec 0038: 1.3 ms of its 1.9 ms GPU per
    /// re-render on Ultra over London, for detail a 192x64 image shows as one or two pixels).
    /// </summary>
    public const uint BlockLayer = 1u << 17;

    // Distance bands (metres, 3D camera distance in the shader; 2D focus distance
    // for loading). See docs/architecture/structures.md "Level of detail".
    private static float NearFadeStart => LodReference ? 9500.0f : 4000.0f;
    private static float NearFadeEnd => LodReference ? 10500.0f : 6000.0f;
    private const float FarFadeStart = 14000.0f;
    private const float FarFadeEnd = 21000.0f;
    private const float NetworkNearFadeStart = 4000.0f;
    private const float NetworkNearFadeEnd = 5500.0f;
    private const float NetworkFarFadeStart = 19000.0f;
    private static double CellLoadRadius => LodReference ? 10700.0 : 6200.0;
    private const float AglRefreshThresholdMeters = 250.0f;

    private float EffectiveStructureScale =>
        LodReference || _qualityDetailScale >= 0.999
            ? 1.0f
            : (float)Math.Clamp(_qualityDetailScale, 0.25, 1.0);

    private float EffectiveNearFadeStart => LodReference ? NearFadeStart : NearFadeStart * EffectiveStructureScale;
    private float EffectiveNearFadeEnd => LodReference ? NearFadeEnd : NearFadeEnd * EffectiveStructureScale;
    private float EffectiveFarFadeStart => FarFadeStart * EffectiveStructureScale;
    private float EffectiveFarFadeEnd => FarFadeEnd * EffectiveStructureScale;
    private float EffectiveNetworkNearFadeStart => NetworkNearFadeStart * EffectiveStructureScale;
    private float EffectiveNetworkNearFadeEnd => NetworkNearFadeEnd * EffectiveStructureScale;
    private float EffectiveNetworkFarFadeStart => NetworkFarFadeStart * EffectiveStructureScale;
    private double EffectiveCellLoadRadius => LodReference ? CellLoadRadius : CellLoadRadius * EffectiveStructureScale;
    private double EffectiveBlockLoadRadius => BlockLoadRadius * EffectiveStructureScale;

    /// <summary>
    /// Review only (--lod-reference): instanced buildings out to ~10 km, so the 4-9.5 km
    /// stretch of the merged L2 band draws as the real buildings it stands in for;
    /// tools/check_lod_continuity.py compares a pose against it. (Much further and the
    /// cell nodes overflow Godot's shader instance-uniform buffer and stop drawing.)
    /// </summary>
    public static bool LodReference { get; set; }
    private const double BlockLoadRadius = 22500.0;
    private const double UnloadHysteresis = 1500.0;
    private const double ShadowRadius = 1000.0;
    private const double LandmarkBuildRadius = 12000.0;
    private const double LandmarkShadowRadius = 3000.0;
    private const float LandmarkNearFadeStart = 2500.0f;
    private const float LandmarkNearFadeEnd = 3000.0f;
    private const float LandmarkFarFadeStart = 35000.0f;
    private const float LandmarkFarFadeEnd = 40000.0f;
    private const float LandmarkNearRange = 7500.0f;
    private const float LandmarkFarRange = 42000.0f;

    private LandmarkPrecinctData? _landmarkData;
    private const double RefocusDistance = 200.0;
    private const double BudgetMilliseconds = 1.5;
    private const double AirfieldMargin = 25.0;
    private const int FloatsPerInstance = 20;   // transform 12 + colour 4 + custom 4
    private const int MaxVerticesPerUpload = 9_600;   // multiple of 6 (whole quads)
    // One mesh instance (and surface) per cell and category; only a category
    // larger than this is split, so the instance count stays far below the old
    // one-per-upload-chunk scheme (spec 0009, geometry-instance headroom). Spec 0031
    // doubles the surface cap from 48,000 to 96,000 to halve multi-surface draw splits
    // in dense cities while keeping MaxVerticesPerUpload at 9,600 for smooth uploads.
    private const int MaxVerticesPerSurface = 96_000;   // multiple of 6 (whole quads)
    private const int SmallScratchPoolThreshold = 65_536;
    private const int MaxPooledScratchLists = 16;
    private const int MaxPooledNetMeshes = 16;
    // Reused encode/zero-fill buffers. The surface and region API takes byte[]
    // and copies it synchronously, so the arrays can be recycled instead of
    // allocating 0.5-1.5 MB of large-object-heap garbage per commit (the main
    // driver of structure-time GC pauses, spec 0009 item 8). Small remainder
    // slices are left to the normal allocator; the pool is capped in bytes and
    // per size so a long flight cannot grow it without bound.
    private const int PooledBufferBytes = 8 * 1024 * 1024;
    private const int MinPooledBufferBytes = 4 * 1024;
    private const int MaxPooledPerSize = 4;
    private readonly Dictionary<int, Stack<byte[]>> _bufferPool = new();
    private byte[]? _zeroBytes;
    private long _pooledBufferBytes;
    private static readonly int[] FlatRoofColours = { 0, 1, 5 };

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
        public int[][] WallIndex { get; set; } = Array.Empty<int[]>();
        public int[][] RoofIndex { get; set; } = Array.Empty<int[]>();
        public int[] Style { get; set; } = Array.Empty<int>();
        public ShaderMaterial InstancedMaterial { get; set; } = null!;
        public ShaderMaterial InstancedMaterialOpaque { get; set; } = null!;
        public ShaderMaterial DamagedInstancedMaterial { get; set; } = null!;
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
        public int GeometryInstances;
        public long Triangles;
        public long Bytes;
    }

    private sealed class Palette
    {
        public float[][] Walls { get; set; } = Array.Empty<float[]>();
        public float[][] Roofs { get; set; } = Array.Empty<float[]>();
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
        public bool[]? RecordInWater { get; set; }
        public bool[]? MeshInWater { get; set; }
        public RoadsideBlockData? RoadsideBlock { get; init; }
        public RoadsideExclusionIndex? RoadsideCell { get; init; }
        public NetworkPolishPlan? Polish { get; init; }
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
        public int PolishCapIndex;
        public int PolishCrossingIndex;
        public int PolishEmbankmentIndex;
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
        public int RoadQuadVertexCursor;
        public NetMesh?[]? BridgeQuadrants;
        public float[]? BridgeQuadMinX;
        public float[]? BridgeQuadMaxX;
        public float[]? BridgeQuadMinZ;
        public float[]? BridgeQuadMaxZ;
        public int BridgeQuadVertexCursor;
        public List<NetMesh>? QuadrantMeshes;
        public Vector4 CommitFade;
        public float CommitRangeEnd;
        public readonly List<TrackedGeometry> TrackedGeometries = new();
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
        public List<CellGeometryBatch>? Batches;
        public List<BlockGeometryBatch>? BlockBatches;
        public readonly List<TrackedGeometry> TrackedGeometries = new();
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
        public required MultiMeshInstance3D Instance { get; init; }
        public float[] Buffer = Array.Empty<float>();
        public OverlayBackRef[] Refs = Array.Empty<OverlayBackRef>();
        public int Capacity;
        public int Count;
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

    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private CompactStructureCatalog _cellCatalog = CompactStructureCatalog.Empty;
    private CompactStructureCatalog _blockCatalog = CompactStructureCatalog.Empty;
    private CompactStructureCatalog? _obstacleCellCatalog;
    private List<StructureObstacleField.PreloadedRegion>? _preloadedObstacleRegions;
    private Region[] _regions = Array.Empty<Region>();
    private readonly Dictionary<long, Node3D> _buildNodes = new();
    private readonly Dictionary<long, Resident> _resident = new();
    private readonly Dictionary<long, List<RoadsideBlockData>> _roadsideBlocks = new();
    private readonly Dictionary<long, List<RoadsideExclusionIndex>> _roadsideCells = new();
    private readonly List<Landmark> _landmarks = new();
    private readonly List<(MeshInstance3D Mesh, float Width, float Height, float MaxScale)> _silhouettes = new();
    internal LandmarkPrecincts Precincts { get; } = new();
    private readonly HashSet<ulong> _landmarkKeys = new();
    private readonly Queue<Landmark> _pendingLandmarks = new();
    private readonly List<Landmark> _loadingLandmarks = new();
    private readonly List<Landmark> _readyLandmarks = new();
    private readonly Dictionary<string, bool> _landmarkExistsCache = new(StringComparer.Ordinal);
    private readonly HashSet<string> _failedModelPaths = new(StringComparer.Ordinal);
    private readonly HashSet<string> _warnedInvalidPlacementLandmarks = new(StringComparer.Ordinal);
    private readonly Dictionary<string, (ResourceLoader.ThreadLoadStatus Status, PackedScene? Scene)> _pollCache = new(StringComparer.Ordinal);
    private readonly List<(Landmark Landmark, string Path, LandmarkVisualMode Mode)> _requeueLandmarks = new();
    private readonly Dictionary<long, int> _requested = new();
    private readonly Queue<Job> _jobs = new();
    private readonly BlockingCollection<Request> _requests = new();
    private readonly ConcurrentQueue<Decoded> _results = new();
    private readonly BoundedPool<List<Vector3>> _smallVec3Pool = new(MaxPooledScratchLists);
    private readonly BoundedPool<List<Vector3>> _largeVec3Pool = new(MaxPooledScratchLists);
    private readonly BoundedPool<List<Vector2>> _smallVec2Pool = new(MaxPooledScratchLists);
    private readonly BoundedPool<List<Vector2>> _largeVec2Pool = new(MaxPooledScratchLists);
    private readonly BoundedPool<List<Color>> _smallColorPool = new(MaxPooledScratchLists);
    private readonly BoundedPool<List<Color>> _largeColorPool = new(MaxPooledScratchLists);
    private readonly BoundedPool<NetMesh> _smallNetMeshPool = new(MaxPooledNetMeshes);
    private readonly BoundedPool<NetMesh> _largeNetMeshPool = new(MaxPooledNetMeshes);
    private static readonly List<Vector3> EmptyVec3 = new(0);
    private static readonly List<Vector2> EmptyVec2 = new(0);
    private static readonly List<Color> EmptyColor = new(0);
    private static readonly NetMesh EmptyNetMesh = new(0);
    private readonly Dictionary<string, PaletteSet> _palettes = new(StringComparer.Ordinal);
    private Thread? _worker;
    private ITerrainSource _map = null!;
    private WaterwayData? _waterways;
    private double _cellSize;
    private double _blockSize;
    private ArrayMesh[] _kit = Array.Empty<ArrayMesh>();
    private int[] _kitTriangles = Array.Empty<int>();
    private ArrayMesh[] _damagedKit = Array.Empty<ArrayMesh>();
    private int[] _damagedKitTriangles = Array.Empty<int>();
    private WorldDestructionState? _destructionState;
    private DestructionClientSync? _destructionSync;
    private StructureDamageFx? _ownedDamageFx;
    private readonly Queue<(int CellX, int CellY, long Key)> _dirtyDamageQueue = new();
    private readonly HashSet<long> _dirtyDamageSet = new();
    private readonly Queue<(int BlockX, int BlockY, long Key)> _dirtyBlockQueue = new();
    private readonly HashSet<long> _dirtyBlockSet = new();
    private BuildingWireEntry[]? _wireScratch;
    private int[]? _razedSectorScratch;
    private byte[]? _blockMaskScratch;
    private CellBuildingDamageSample[]? _blockSampleScratch;
    private readonly List<ResidentBlockBuildingDamage> _residentBlockDamageScratch = new();
    private readonly List<(double Distance, Request Request, long Key)> _wantedScratch = new();
    private readonly List<long> _dropScratch = new();
    private readonly List<long> _staleRequestsScratch = new();
    private bool _visualProof;
    private static readonly Transform3D ZeroTransform =
        new(new Basis(Vector3.Zero, Vector3.Zero, Vector3.Zero), Vector3.Zero);
    private static readonly StringName ParamNightBlackout = new("night_blackout");
    private float _appliedNightBlackout = -1.0f;
    private VolumetricCloudShadowBinding _volumetricCloudShadow;
    private bool _hasAppliedVolumetricCloudShadow;
    private ShaderMaterial _networkMaterial = null!;
    private ShaderMaterial _networkBridgeOpaqueMaterial = null!;
    private ShaderMaterial _networkRoadMaterial = null!;
    private ShaderMaterial _networkRoadOpaqueMaterial = null!;
    private Shader? _structureOpaqueShader;
    private static readonly StringName ParamScorchFactor = new("scorch_factor");
    private const string LandmarkPackedSingleName = "LandmarkPackedSingle";
    private const string LandmarkPackedDoubleName = "LandmarkPackedDouble";
    private static ShaderMaterial? s_landmarkPackedSingle;
    private static ShaderMaterial? s_landmarkPackedDouble;
    private static ShaderMaterial? s_landmarkPackedFarSingle;
    private static ShaderMaterial? s_landmarkPackedFarDouble;
    private MeshInstance3D? _landmarkPrewarmMesh;
    private int _landmarkPrewarmFramesLeft;
    // Raw surface layout shared by the baked and network meshes: positions and
    // the interleaved colour/UV/UV2 attribute buffer. The renderer allocates the
    // surface once; slices then patch regions in place (spec 0009 headroom).
    private RenderingServer.ArrayFormat _surfaceFormat;
    private int _vertexStride;
    private int _attributeStride;
    private int _colourOffset;
    private int _uvOffset;
    private int _uv2Offset;
    private PaletteSet _defaultPalette = null!;
    private double _focusEast = double.NaN;
    private double _focusNorth = double.NaN;
    private double _workMilliseconds;
    private long _landmarkBytes;
    private bool _enabled;
    private double _qualityDetailScale = 1.0;
    private bool _qualityAllowShadows = true;
    private float _currentAgl = 500.0f;
    private bool _hasCameraAgl;

    public bool IsEnabled => _enabled;
    internal int RoadsideRevision { get; private set; }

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

    internal void CopyRoadsideBlocks(List<RoadsideBlockData> dest)
    {
        dest.Clear();
        foreach (List<RoadsideBlockData> list in _roadsideBlocks.Values)
        {
            for (int i = 0; i < list.Count; i++)
            {
                dest.Add(list[i]);
            }
        }
    }

    internal void CopyRoadsideExclusions(RoadsideExclusionSnapshot dest) =>
        dest.CopyFrom(_cellSize, _roadsideCells, _blockSize, _roadsideBlocks);

    internal bool IsRoadsideBlocked(double east, double north) =>
        IsBlockedInTables(east, north, _cellSize, _roadsideCells, _blockSize, _roadsideBlocks);

    private static bool IsBlockedInTables(
        double east,
        double north,
        double cellSize,
        Dictionary<long, List<RoadsideExclusionIndex>> roadsideCells,
        double blockSize,
        Dictionary<long, List<RoadsideBlockData>> roadsideBlocks)
    {
        const double borderMargin = 24.0;
        if (cellSize > 0.0)
        {
            int cx = (int)Math.Floor(east / cellSize);
            int cy = (int)Math.Floor(north / cellSize);
            double localE = east - cx * cellSize;
            double localN = north - cy * cellSize;
            int minDx = localE < borderMargin ? -1 : 0;
            int maxDx = cellSize - localE < borderMargin ? 1 : 0;
            int minDy = localN < borderMargin ? -1 : 0;
            int maxDy = cellSize - localN < borderMargin ? 1 : 0;
            for (int dy = minDy; dy <= maxDy; dy++)
            {
                for (int dx = minDx; dx <= maxDx; dx++)
                {
                    if (!roadsideCells.TryGetValue(Key(Kind.Cell, cx + dx, cy + dy), out List<RoadsideExclusionIndex>? cells))
                    {
                        continue;
                    }

                    for (int i = 0; i < cells.Count; i++)
                    {
                        if (cells[i].IsBlocked(east, north))
                        {
                            return true;
                        }
                    }
                }
            }
        }

        if (blockSize > 0.0)
        {
            int bx = (int)Math.Floor(east / blockSize);
            int by = (int)Math.Floor(north / blockSize);
            double localE = east - bx * blockSize;
            double localN = north - by * blockSize;
            int minDx = localE < borderMargin ? -1 : 0;
            int maxDx = blockSize - localE < borderMargin ? 1 : 0;
            int minDy = localN < borderMargin ? -1 : 0;
            int maxDy = blockSize - localN < borderMargin ? 1 : 0;
            for (int dy = minDy; dy <= maxDy; dy++)
            {
                for (int dx = minDx; dx <= maxDx; dx++)
                {
                    if (!roadsideBlocks.TryGetValue(Key(Kind.Block, bx + dx, by + dy), out List<RoadsideBlockData>? blocks))
                    {
                        continue;
                    }

                    for (int i = 0; i < blocks.Count; i++)
                    {
                        RoadsideExclusionIndex ex = blocks[i].Exclusion;
                        if (ex.IsUrban(east, north) || ex.IsNearBuilding(east, north) || ex.IsNearBridge(east, north))
                        {
                            return true;
                        }
                    }
                }
            }
        }

        return false;
    }

    /// <summary>True when the bundle carries roads/railways (OsmDetail then skips roads).</summary>
    public bool HasNetwork { get; private set; }
    public int ResidentCells { get; private set; }
    public int ResidentBlocks { get; private set; }
    public int ResidentInstances { get; private set; }

    /// <summary>
    /// <see cref="GeometryInstance3D"/> nodes under resident cells/blocks. Each is at
    /// least one draw call per pass when visible, so this is a resident upper bound
    /// (not frustum-culled).
    /// </summary>
    public int ResidentGeometryInstances { get; private set; }

    /// <summary>Σ instance count × triangle count of that roof's kit mesh.</summary>
    public long ResidentTrianglesInstanced { get; private set; }

    /// <summary>Extruded footprints and L2 block prisms, vertices/3.</summary>
    public long ResidentTrianglesBaked { get; private set; }

    /// <summary>Roads and bridges, vertices/3.</summary>
    public long ResidentTrianglesNetwork { get; private set; }

    public int PendingCount => _requested.Count + _jobs.Count + _pendingLandmarks.Count
        + _loadingLandmarks.Count + _readyLandmarks.Count;

    internal readonly record struct DestructionRenderDiagnostics(
        int ResidentCellsWithOverlays,
        int OverlayInstanceCount,
        int ResidentBlocksWithMask,
        int BuiltDamagedLandmarks,
        int DirtyCellQueue,
        int DirtyBlockQueue);

    internal DestructionRenderDiagnostics GetDestructionDiagnostics()
    {
        int cellsWithOverlays = 0;
        int overlayInstances = 0;
        int blocksWithMask = 0;
        foreach (Resident res in _resident.Values)
        {
            if (res.Kind == Kind.Cell && res.Batches is { } cellBatches)
            {
                bool anyOverlay = false;
                for (int b = 0; b < cellBatches.Count; b++)
                {
                    CellGeometryBatch cb = cellBatches[b];
                    for (int k = 0; k < cb.Overlays.Length; k++)
                    {
                        if (cb.Overlays[k] is { Count: > 0 } layer)
                        {
                            anyOverlay = true;
                            overlayInstances += layer.Count;
                        }
                    }
                }
                if (anyOverlay)
                {
                    cellsWithOverlays++;
                }
            }
            else if (res.Kind == Kind.Block && res.BlockBatches is { } blockBatches)
            {
                for (int b = 0; b < blockBatches.Count; b++)
                {
                    if (blockBatches[b].HasMaskApplied)
                    {
                        blocksWithMask++;
                        break;
                    }
                }
            }
        }

        int damagedLandmarks = 0;
        for (int i = 0; i < _landmarks.Count; i++)
        {
            Landmark lm = _landmarks[i];
            if (lm.Built && (lm.AppliedStage != DamageStage.Intact || lm.AppliedScorch > 0))
            {
                damagedLandmarks++;
            }
        }

        return new DestructionRenderDiagnostics(
            cellsWithOverlays,
            overlayInstances,
            blocksWithMask,
            damagedLandmarks,
            _dirtyDamageQueue.Count,
            _dirtyBlockQueue.Count);
    }

    /// <summary>
    /// Worst main-thread streaming frame from spawn, excluding runtime GC pause
    /// time. A stop-the-world collection stalls every subsystem, so it is not
    /// attributable to a structure step; the steps themselves stay inside the
    /// budget (spec 0009 step 16c).
    /// </summary>
    public double WorstCommitMilliseconds { get; private set; }
    internal GlobeRender? Globe { get; set; }
    internal bool MeasureCells { get; set; }
    internal List<double> CellLoadSamples { get; } = new();
    internal List<double> CellCommitSamples { get; } = new();

    /// <summary>Frames that ran structure work (jobs or commits).</summary>
    public int WorkFrames { get; private set; }

    /// <summary>
    /// Mean main-thread streaming time over <see cref="WorkFrames"/>, from spawn;
    /// it is never reset. Runtime GC pauses are excluded, as for
    /// <see cref="WorstCommitMilliseconds"/>.
    /// </summary>
    public double AverageCommitMilliseconds =>
        WorkFrames == 0 ? 0.0 : _workMilliseconds / WorkFrames;

    public double ResidentMegabytes
    {
        get
        {
            long bytes = _landmarkBytes;
            foreach (Resident r in _resident.Values)
            {
                bytes += r.Bytes;
            }

            return bytes / (1024.0 * 1024.0);
        }
    }

    /// <summary>
    /// Discovers every <c>res://assets/terrain/*/structures/manifest.json</c> with a
    /// valid v2 manifest, orders the regions by their registry lists and merges the
    /// catalogs (spec 0010 P7). Returns false (and stays inert) when no bundle is
    /// installed.
    /// </summary>
    public bool Build(ITerrainSource map)
    {
        _map = map;
        _waterways = (map as CarvedTerrain)?.Waterways;
        StructureWorldBounds? bounds = map.HalfExtent < 1_000_000.0
            ? new StructureWorldBounds(
                map.Meta.Origin.Easting - map.HalfExtent - 48_000.0,
                map.Meta.Origin.Northing - map.HalfExtent - 48_000.0,
                map.Meta.Origin.Easting + map.HalfExtent + 48_000.0,
                map.Meta.Origin.Northing + map.HalfExtent + 48_000.0)
            : null;
        List<Bundle> bundles = OrderBundles(DiscoverBundles(bounds));
        // Hand the ordered directories to the obstacle bootstrap that runs next, so it does
        // not parse every region manifest a second time (~0.1-0.5 s per region).
        _orderedDirectoriesHandoff = bundles.ConvertAll(bundle => bundle.Directory);
        if (bundles.Count == 0)
        {
            GD.Print("Structures: no bundle for this theatre");
            return false;
        }

        _cellSize = bundles[0].Manifest.CellSizeMeters;
        _blockSize = bundles[0].Manifest.BlockSizeMeters > 0.0
            ? bundles[0].Manifest.BlockSizeMeters : 8000.0;
        foreach (Bundle bundle in bundles)
        {
            if (bundle.Manifest.CellSizeMeters != _cellSize
                || (bundle.Manifest.BlockSizeMeters > 0.0
                    && bundle.Manifest.BlockSizeMeters != _blockSize))
            {
                GD.PushWarning($"Structures: region {bundle.Id} uses a different cell grid "
                               + $"({bundle.Manifest.CellSizeMeters:0}/"
                               + $"{bundle.Manifest.BlockSizeMeters:0} m); using "
                               + $"{_cellSize:0}/{_blockSize:0} m");
            }
        }

        var shader = GD.Load<Shader>("res://assets/shaders/structure.gdshader");
        var instancedShader = GD.Load<Shader>("res://assets/shaders/structure_cull_back.gdshader");
        var cullBackOpaqueShader = GD.Load<Shader>("res://assets/shaders/structure_cull_back_opaque.gdshader");
        var blockOpaqueShader = GD.Load<Shader>("res://assets/shaders/structure_block_opaque.gdshader");
        _structureOpaqueShader = GD.Load<Shader>("res://assets/shaders/structure_opaque.gdshader");
        bool lodDebug = Array.IndexOf(OS.GetCmdlineUserArgs(), "--lod-debug-structures") >= 0;
        _networkMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/network.gdshader"),
        };
        _networkBridgeOpaqueMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/network_opaque.gdshader"),
        };
        _networkRoadMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/network_cull_back.gdshader"),
        };
        _networkRoadOpaqueMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/network_cull_back_opaque.gdshader"),
        };

        // One material pair per palette name, shared by every region that uses it.
        var regions = new List<Region>(bundles.Count);
        foreach (Bundle bundle in bundles)
        {
            string paletteName = string.IsNullOrEmpty(bundle.Manifest.Palette)
                ? "normandy" : bundle.Manifest.Palette;
            if (!_palettes.TryGetValue(paletteName, out PaletteSet? palette))
            {
                palette = LoadPaletteSet(paletteName);
                palette.InstancedMaterial = NewMaterial(instancedShader, palette, instanced: true);
                palette.InstancedMaterialOpaque = NewMaterial(cullBackOpaqueShader, palette, instanced: true);
                palette.DamagedInstancedMaterial = NewMaterial(shader, palette, instanced: true);
                palette.BakedMaterial = NewMaterial(instancedShader, palette, instanced: false);
                palette.BakedMaterialOpaque = NewMaterial(cullBackOpaqueShader, palette, instanced: false);
                palette.BlockMaterialOpaque = NewMaterial(blockOpaqueShader, palette, instanced: false);
                palette.BakedDoubleSidedMaterial = NewMaterial(shader, palette, instanced: false);
                if (lodDebug)
                {
                    palette.InstancedMaterial.SetShaderParameter("lod_debug", true);
                    palette.InstancedMaterialOpaque.SetShaderParameter("lod_debug", true);
                    palette.DamagedInstancedMaterial.SetShaderParameter("lod_debug", true);
                    palette.BakedMaterial.SetShaderParameter("lod_debug", true);
                    palette.BakedMaterialOpaque.SetShaderParameter("lod_debug", true);
                    palette.BlockMaterialOpaque.SetShaderParameter("lod_debug", true);
                    palette.BakedDoubleSidedMaterial.SetShaderParameter("lod_debug", true);
                }
                _palettes.Add(paletteName, palette);
            }

            regions.Add(new Region
            {
                Id = bundle.Id,
                Directory = bundle.Directory,
                Manifest = bundle.Manifest,
                Palette = palette,
            });
        }

        _defaultPalette = regions[0].Palette;
        _regions = regions.ToArray();

        // Merge catalogs by key into reference-free flat arrays so ~1.17M cell/block entries
        // add zero GC reference graph pressure while preserving per-key region order (spec 0010 P7).
        var cellBuilder = new CompactStructureCatalog.Builder(isBlock: false);
        var blockBuilder = new CompactStructureCatalog.Builder(isBlock: true);
        var obstacleCellBuilder = new CompactStructureCatalog.Builder(isBlock: false);
        var preloadedObstacleRegions = new List<StructureObstacleField.PreloadedRegion>(_regions.Length);
        for (int regionIndex = 0; regionIndex < _regions.Length; regionIndex++)
        {
            Region region = _regions[regionIndex];
            preloadedObstacleRegions.Add(new StructureObstacleField.PreloadedRegion
            {
                Id = region.Id,
                Directory = ProjectSettings.GlobalizePath(region.Directory),
                CellSizeMeters = region.Manifest.CellSizeMeters,
                Registry = region.Manifest.Registry,
                Era = region.Manifest.Era,
                Year = region.Manifest.Year,
                Sources = region.Manifest.Sources,
            });
            foreach (Entry entry in region.Manifest.Cells)
            {
                cellBuilder.Add(Key(Kind.Cell, entry.X, entry.Y), entry.X, entry.Y, (ushort)regionIndex, entry.File);
                obstacleCellBuilder.Add(
                    StructureObstacleField.MakeKey(entry.X, entry.Y),
                    entry.X,
                    entry.Y,
                    (ushort)regionIndex,
                    entry.File);
                region.Cells++;
                HasNetwork |= entry.Lines > 0;
            }

            foreach (Entry entry in region.Manifest.Blocks)
            {
                blockBuilder.Add(Key(Kind.Block, entry.X, entry.Y), entry.X, entry.Y, (ushort)regionIndex, entry.File);
                region.Blocks++;
                HasNetwork |= entry.Lines > 0;
            }

            // Release the parsed manifest cell/block lists and File strings right after packing.
            region.Manifest.Cells.Clear();
            region.Manifest.Cells.TrimExcess();
            region.Manifest.Blocks.Clear();
            region.Manifest.Blocks.TrimExcess();
        }

        _cellCatalog = cellBuilder.Build();
        _blockCatalog = blockBuilder.Build();
        _obstacleCellCatalog = obstacleCellBuilder.Build();
        _preloadedObstacleRegions = preloadedObstacleRegions;
        _cellCatalog.ForEachSharedKey((_, entries) => WarnConflictingSharedKey(_regions, entries, "cell"));
        _blockCatalog.ForEachSharedKey((_, entries) => WarnConflictingSharedKey(_regions, entries, "block"));

        LoadingScreen.Step("Placing towns and structures: landmarks");
        _landmarkData = LandmarkPrecinctData.Load();
        foreach (Region region in regions)
        {
            LoadLandmarks(region.Directory, _landmarkData, _landmarkKeys, Precincts, _landmarks,
                region.Palette, _landmarkExistsCache);
        }
        if (Precincts.Count > 0)
            GD.Print($"Structures: {Precincts.Count} authored visual precinct(s)");

        LoadingScreen.Step("Placing towns and structures: building kit");
        _kit = StructureKit.BuildAll();
        _kitTriangles = new int[_kit.Length];
        for (int i = 0; i < _kit.Length; i++)
        {
            Godot.Collections.Array arrays = _kit[i].SurfaceGetArrays(0);
            _kitTriangles[i] = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length / 3;
        }

        _damagedKit = StructureKit.BuildDamagedAll();
        _damagedKitTriangles = new int[_damagedKit.Length];
        for (int i = 1; i < _damagedKit.Length; i++)
        {
            Godot.Collections.Array arrays = _damagedKit[i].SurfaceGetArrays(0);
            _damagedKitTriangles[i] = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array().Length / 3;
        }

        if (Array.IndexOf(OS.GetCmdlineUserArgs(), "--destruction-visual-proof") >= 0)
        {
            _visualProof = true;
            if (_destructionState is null)
            {
                SetDestructionState(new WorldDestructionState());
            }

            ApplyVisualProofLandmarksAndBlocks();
            _ownedDamageFx = new StructureDamageFx
            {
                Name = "VisualProofDamageFx",
                Globe = Globe,
            };
            AddChild(_ownedDamageFx);
            _ownedDamageFx.Bind(this, _destructionState, _destructionSync, _map, origin: null);
        }

        InitSurfaceLayout();
        VerifyBufferLayout();
        LoadingScreen.Step("Placing towns and structures: warm-up");
        WarmUp();

        _worker = new Thread(WorkerLoop) { IsBackground = true, Name = "structures-io" };
        _worker.Start();
        _enabled = true;
        var summary = new System.Text.StringBuilder("Structures:");
        foreach (Region region in regions)
        {
            if (summary.Length > "Structures:".Length)
            {
                summary.Append(',');
            }

            summary.Append(' ').Append(region.Id)
                .Append(" (").Append(region.Cells).Append(" cells, ")
                .Append(region.Blocks).Append(" blocks)");
        }

        summary.Append("; ").Append(_cellCatalog.KeyCount).Append(" cells @ ")
            .Append(_cellSize.ToString("0")).Append(" m, ")
            .Append(_blockCatalog.KeyCount).Append(" blocks @ ")
            .Append(_blockSize.ToString("0")).Append(" m; palettes ")
            .Append(string.Join(", ", _palettes.Keys));
        GD.Print(summary.ToString());
        GD.Print($"Structures: {_cellCatalog.SharedKeyCount} "
                 + $"cell(s) and {_blockCatalog.SharedKeyCount} "
                 + "block(s) shared by several regions");
        return true;
    }

    internal StructureObstacleField? TryCreateObstacleField(
        IGroundSurface ground,
        Func<double, double, bool>? excluded,
        IStructureBuildingFilter? buildingFilter = null,
        IBuildingDamageReader? damageReader = null,
        int maxLoadedCells = StructureObstacleField.DefaultMaxCells)
    {
        if (!_enabled || _obstacleCellCatalog is null || _preloadedObstacleRegions is null)
        {
            return null;
        }

        CompactStructureCatalog catalog = _obstacleCellCatalog;
        List<StructureObstacleField.PreloadedRegion> regions = _preloadedObstacleRegions;
        _obstacleCellCatalog = null;
        _preloadedObstacleRegions = null;
        return StructureObstacleField.FromPreloaded(
            regions, catalog, ground, excluded, buildingFilter, damageReader, maxLoadedCells);
    }

    private static List<Bundle> DiscoverBundles(StructureWorldBounds? bounds = null)
    {
        var bundles = new List<Bundle>();
        string[] directories;
        try
        {
            directories = DirAccess.GetDirectoriesAt("res://assets/terrain");
        }
        catch (Exception error)
        {
            GD.PushError($"Structures: cannot list terrain bundles: {error.Message}");
            return bundles;
        }

        Array.Sort(directories, StringComparer.Ordinal);
        var osCandidates = new List<(string Id, string Directory, string ManifestPath, string GlobalPath)>();
        var godotCandidates = new List<(string Id, string Directory, string ManifestPath)>();

        foreach (string id in directories)
        {
            string directory = $"res://assets/terrain/{id}/structures";
            string manifestPath = $"{directory}/manifest.json";
            if (!FileAccess.FileExists(manifestPath))
            {
                continue;
            }

            string globalPath = ProjectSettings.GlobalizePath(manifestPath);
            if (File.Exists(globalPath))
            {
                if (bounds.HasValue
                    && StructureObstacleField.TryReadManifestBounds(globalPath, out StructureWorldBounds regionBounds)
                    && !bounds.Value.Intersects(regionBounds))
                {
                    continue;
                }

                osCandidates.Add((id, directory, manifestPath, globalPath));
            }
            else
            {
                if (bounds.HasValue)
                {
                    using FileAccess? fa = FileAccess.Open(manifestPath, FileAccess.ModeFlags.Read);
                    if (fa is not null)
                    {
                        byte[] prefix = fa.GetBuffer(16 * 1024);
                        if (StructureObstacleField.TryReadManifestBounds(prefix, out StructureWorldBounds regionBounds)
                            && !bounds.Value.Intersects(regionBounds))
                        {
                            continue;
                        }
                    }
                }

                godotCandidates.Add((id, directory, manifestPath));
            }
        }

        if (osCandidates.Count > 0)
        {
            var parsed = new Bundle?[osCandidates.Count];
            var errors = new string?[osCandidates.Count];
            System.Threading.Tasks.Parallel.For(0, osCandidates.Count, i =>
            {
                (string id, string directory, string manifestPath, string globalPath) = osCandidates[i];
                Manifest? manifest;
                try
                {
                    manifest = JsonSerializer.Deserialize<Manifest>(
                        File.ReadAllText(globalPath), Options);
                }
                catch (JsonException error)
                {
                    errors[i] = $"Structures manifest unreadable: {manifestPath}: {error.Message}";
                    return;
                }
                catch (IOException error)
                {
                    errors[i] = $"Structures manifest unreadable: {manifestPath}: {error.Message}";
                    return;
                }

                if (manifest is null || manifest.Version != StructureCell.FormatVersion
                    || manifest.CellSizeMeters <= 0.0)
                {
                    errors[i] = $"Structures manifest invalid or wrong version: {manifestPath}";
                    return;
                }

                parsed[i] = new Bundle(id, directory, manifest);
            });

            for (int i = 0; i < parsed.Length; i++)
            {
                if (errors[i] is { } err)
                {
                    GD.PushError(err);
                }
                else if (parsed[i] is { } bundle)
                {
                    bundles.Add(bundle);
                }
            }
        }

        foreach ((string id, string directory, string manifestPath) in godotCandidates)
        {
            LoadingScreen.Step($"Placing towns and structures: {id}");
            Manifest? manifest;
            try
            {
                manifest = JsonSerializer.Deserialize<Manifest>(
                    FileAccess.GetFileAsString(manifestPath), Options);
            }
            catch (JsonException error)
            {
                GD.PushError($"Structures manifest unreadable: {manifestPath}: {error.Message}");
                continue;
            }

            if (manifest is null || manifest.Version != StructureCell.FormatVersion
                || manifest.CellSizeMeters <= 0.0)
            {
                GD.PushError($"Structures manifest invalid or wrong version: {manifestPath}");
                continue;
            }

            bundles.Add(new Bundle(id, directory, manifest));
        }

        return bundles;
    }

    /// <summary>
    /// Orders region bundles by the registry lists in their manifests: every entry
    /// precedes the regions after it, and ids break ties (spec 0010 P7).
    /// </summary>
    private static List<Bundle> OrderBundles(List<Bundle> bundles)
    {
        var byId = new Dictionary<string, Bundle>(StringComparer.Ordinal);
        foreach (Bundle bundle in bundles)
        {
            byId[bundle.Id] = bundle;
        }

        var predecessors = new Dictionary<string, HashSet<string>>(StringComparer.Ordinal);
        foreach (Bundle bundle in bundles)
        {
            predecessors[bundle.Id] = new HashSet<string>(StringComparer.Ordinal);
        }

        foreach (Bundle bundle in bundles)
        {
            List<string> registry = bundle.Manifest.Registry;
            for (int i = 0; i < registry.Count; i++)
            {
                if (!byId.ContainsKey(registry[i]))
                {
                    continue;
                }

                for (int j = i + 1; j < registry.Count; j++)
                {
                    if (byId.ContainsKey(registry[j]))
                    {
                        predecessors[registry[j]].Add(registry[i]);
                    }
                }
            }
        }

        var ready = new SortedSet<string>(StringComparer.Ordinal);
        foreach (Bundle bundle in bundles)
        {
            if (predecessors[bundle.Id].Count == 0)
            {
                ready.Add(bundle.Id);
            }
        }

        var ordered = new List<Bundle>(bundles.Count);
        var done = new HashSet<string>(StringComparer.Ordinal);
        while (done.Count < bundles.Count)
        {
            if (ready.Count == 0)
            {
                GD.PushWarning("Structures: region registry order is cyclic; using id order");
                var remaining = new SortedSet<string>(StringComparer.Ordinal);
                foreach (Bundle bundle in bundles)
                {
                    if (!done.Contains(bundle.Id))
                    {
                        remaining.Add(bundle.Id);
                    }
                }

                foreach (string id in remaining)
                {
                    done.Add(id);
                    ordered.Add(byId[id]);
                }

                break;
            }

            string next = ready.Min!;
            ready.Remove(next);
            done.Add(next);
            ordered.Add(byId[next]);
            foreach (Bundle bundle in bundles)
            {
                if (!done.Contains(bundle.Id) && predecessors[bundle.Id].Remove(next)
                    && predecessors[bundle.Id].Count == 0)
                {
                    ready.Add(bundle.Id);
                }
            }
        }

        return ordered;
    }

    private static void WarnConflictingSharedKey(
        Region[] regions,
        ReadOnlySpan<CompactStructureCatalog.EntryRef> entries,
        string kind)
    {
        if (entries.Length < 2)
        {
            return;
        }

        // Shared keys are expected and legal between extract-outline regions.
        // A bounds-owned region sharing a key means two whole-cell writers may
        // disagree, which is the one case worth a warning (spec 0010 P7).
        for (int i = 0; i < entries.Length; i++)
        {
            ref readonly CompactStructureCatalog.EntryRef entry = ref entries[i];
            Region region = regions[entry.RegionIndex];
            if (region.Manifest.Ownership != "extracts")
            {
                GD.PushWarning($"Structures: region {region.Id} uses bounds "
                               + $"ownership but shares {kind} ({entry.X}, {entry.Y}) "
                               + $"with {entries.Length - 1} other bundle(s); contents "
                               + "may overlap");
                return;
            }
        }
    }

    /// <summary>
    /// Runs the hot streaming paths once on throwaway data so the first cell that
    /// enters the ring never pays for JIT mid-stream (spec 0009 step 16c). The
    /// synthetic record and lines sit beside the airfield, outside its clear zone,
    /// and nothing they produce is kept.
    /// </summary>
    private void WarmUp()
    {
        const double east = 1500.0, north = 5900.0;
        _map.HeightAt(east, north);
        _map.HeightAt(east + 4.0, north - 3.0);

        var job = new Job
        {
            Decoded = new Decoded { Request = new Request(Kind.Cell, 0, 0, "") },
            Key = 0,
            Buffers = new float[StructureCell.RoofCount][],
            Filled = new int[StructureCell.RoofCount],
        };
        for (int roof = 0; roof < StructureCell.RoofCount; roof++)
        {
            job.Buffers[roof] = new float[FloatsPerInstance];
        }

        var record = new StructureCell.Record
        {
            Id = 1,
            East = (float)east,
            North = (float)north,
            Yaw = 0.3f,
            Length = 9.0f,
            Width = 7.0f,
            Eave = 6.0f,
            Roof = StructureCell.Roof.Gable,
            Pitch = 45,
            Archetype = 0,
            Variant = 0,
        };
        AddInstance(job, record, 0.0, 0.0, 0.0, 0.0);

        var roads = new NetMesh();
        var bridges = new NetMesh();
        var frame = new StructureNetwork.Frame(0.0, 0.0, 0.0, 0.0);
        var road = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Tertiary,
            Width = 6.0f,
            Points = new[] { (float)east, (float)north, (float)east + 80.0f, (float)north },
        };
        StructureNetwork.AddLine(roads, bridges, road, frame, _map);
        var bridge = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Secondary,
            Flags = StructureCell.LineBridge,
            Bridge = StructureCell.Bridge.StoneArch,
            Width = 8.0f,
            Points = new[]
            {
                (float)east, (float)north, (float)east + 60.0f, (float)north + 10.0f,
            },
        };
        StructureNetwork.AddLine(roads, bridges, bridge, frame, _map);
        var warmData = new StructureCell.Data
        {
            Lines = new[]
            {
                road,
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Primary,
                    Width = 7.5f,
                    Points = new[] { (float)east + 40.0f, (float)north - 30.0f, (float)east + 40.0f, (float)north + 30.0f },
                },
                new StructureCell.Line
                {
                    Kind = StructureCell.LineKind.Rail,
                    Width = 3.8f,
                    Points = new[] { (float)east + 20.0f, (float)north - 30.0f, (float)east + 20.0f, (float)north + 30.0f },
                },
            },
        };
        var warmPlan = NetworkPolishPlanner.Plan(warmData);
        if (warmPlan.JunctionCaps.Count > 0)
            StructureNetwork.AddJunctionCap(roads, warmPlan.JunctionCaps[0], frame, _map);
        if (warmPlan.LevelCrossings.Count > 0)
            StructureNetwork.AddLevelCrossing(roads, warmPlan.LevelCrossings[0], frame, _map);
        if (warmPlan.Embankments.Count > 0)
            StructureNetwork.AddRailEmbankment(roads, warmPlan.Embankments[0], warmPlan.EmbankmentNodes, frame, _map);
        WarmLandmarks();

        // Warm damage index/mapping JIT paths at load time so first-bomb frames never spike.
        var warmRecords = new[]
        {
            new ResidentRecordRef(8UL, 0, 0, 0, 0),
            new ResidentRecordRef(16UL, 1, 0, 1, 0),
        };
        var warmIndex = new StructureCellDamageIndex(warmRecords, Array.Empty<ResidentExtrudedSlice>());
        warmIndex.FindRecordRange(8UL, out _, out _);
        warmIndex.GetSubSectorRange(0, out _, out _);
        _ = StructureDestructionMapping.ScorchFactor(new BuildingDamageFlags(DamageStage.Light));
        _ = StructureDestructionMapping.SelectDamagedMeshKind(DamageStage.Gutted, 8UL);
    }

    /// <summary>
    /// Compiles every landmark recipe before the first one streams in. The works
    /// recipe in particular is a few thousand triangles and several helpers; a
    /// cold JIT on first approach would otherwise show up as a streaming spike
    /// (spec 0009 step 13c review).
    /// </summary>
    private static void WarmLandmarks()
    {
        var ring = new[]
        {
            new Vector2(-20.0f, -15.0f), new Vector2(20.0f, -15.0f),
            new Vector2(20.0f, 15.0f), new Vector2(-20.0f, 15.0f),
        };
        Color palette = new(3.0f / 15.0f, 5.0f / 15.0f, 4.0f / 15.0f, 0.5f);
        var parameters = new LandmarkKit.Params { Chimneys = 2, Key = 1UL };
        var parts = new Dictionary<string, int>();
        var road = new NetMesh(64);
        LandmarkKit.GroundHeight flat = (_, _) => 0.0f;
        string[] kinds =
        {
            "castle", "chateau", "church", "abbey", "cathedral", "lighthouse",
            "works", "bridge_bascule", "dam", "tower",
        };
        foreach (string kind in kinds)
        {
            string style = kind switch
            {
                "works" => "steelworks",
                "abbey" => "romanesque",
                "cathedral" => "gothic",
                "dam" => "arch",
                _ => "",
            };
            LandmarkKit.Build(kind, ring, 20.0f, style, parameters, palette,
                coarse: false, flat, parts, road);
            LandmarkKit.Build(kind, ring, 20.0f, style, parameters, palette,
                coarse: true, flat, parts, road);
        }
    }

    public override void _Ready()
    {
        if (!_enabled)
        {
            return;
        }

        EnsureLandmarkPackedMaterials();
        SpawnLandmarkPipelinePrewarm();
    }

    public override void _ExitTree()
    {
        if (_landmarkPrewarmMesh is not null && IsInstanceValid(_landmarkPrewarmMesh))
        {
            _landmarkPrewarmMesh.QueueFree();
            _landmarkPrewarmMesh = null;
        }
        if (_destructionState is not null)
        {
            _destructionState.CellUpdated -= OnDestructionCellUpdated;
            _destructionState.LandmarksUpdated -= OnDestructionLandmarksUpdated;
            _destructionState = null;
        }
        if (_destructionSync is not null)
        {
            _destructionSync.BlockSummarySynced -= OnDestructionBlockSummarySynced;
            _destructionSync = null;
        }
        _dirtyDamageQueue.Clear();
        _dirtyDamageSet.Clear();
        _dirtyBlockQueue.Clear();
        _dirtyBlockSet.Clear();
        _loadingLandmarks.Clear();
        _readyLandmarks.Clear();
        _pendingLandmarks.Clear();
        _requests.CompleteAdding();
        _worker?.Join(500);
        while (_results.TryDequeue(out Decoded? pendingDecoded))
        {
            ReturnDecodedBuffers(pendingDecoded);
        }
        while (_jobs.Count > 0)
        {
            ReturnJobBuffers(_jobs.Dequeue(), retainExtrudedAttrs: false);
        }
        _smallVec3Pool.Clear();
        _largeVec3Pool.Clear();
        _smallVec2Pool.Clear();
        _largeVec2Pool.Clear();
        _smallColorPool.Clear();
        _largeColorPool.Clear();
        _smallNetMeshPool.Clear();
        _largeNetMeshPool.Clear();
    }

    /// <summary>
    /// Binds an authoritative or client-synced <see cref="WorldDestructionState"/> so
    /// L0/L1 buildings, L2 block masks/towers, and landmarks render live damage transitions.
    /// Passing <c>null</c> keeps intact streaming with zero overhead and zero allocations.
    /// </summary>
    public void SetDestructionState(WorldDestructionState? state)
    {
        if (ReferenceEquals(_destructionState, state))
        {
            return;
        }

        if (_destructionState is not null)
        {
            _destructionState.CellUpdated -= OnDestructionCellUpdated;
            _destructionState.LandmarksUpdated -= OnDestructionLandmarksUpdated;
        }

        _dirtyDamageQueue.Clear();
        _dirtyDamageSet.Clear();
        _dirtyBlockQueue.Clear();
        _dirtyBlockSet.Clear();
        _destructionState = state;

        if (_destructionState is null)
        {
            return;
        }

        _wireScratch ??= new BuildingWireEntry[WorldDestructionState.DefaultMaxTrackedPerCell];
        _razedSectorScratch ??= new int[RazedSectorMask.SectorCount];
        _blockMaskScratch ??= new byte[StructureBlockDamageMask.MaskByteCount];
        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        _destructionState.CellUpdated += OnDestructionCellUpdated;
        _destructionState.LandmarksUpdated += OnDestructionLandmarksUpdated;

        // Enqueue any already-resident cells and blocks that have non-default damage in the new state.
        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind == Kind.Cell && resident.Batches is not null)
            {
                (int cx, int cy) = Unkey(key);
                if (_destructionState.GetCellRevision(cx, cy) > 0
                    || !_destructionState.GetRazedMask(cx, cy).IsEmpty)
                {
                    EnqueueDirtyCell(cx, cy, key);
                }
            }
            else if (resident.Kind == Kind.Block && resident.BlockBatches is not null)
            {
                (int bx, int by) = Unkey(key);
                if (HasAnyBlockDamage(bx, by))
                {
                    EnqueueDirtyBlock(bx, by, key);
                }
            }
        }

        OnDestructionLandmarksUpdated(_destructionState.LandmarkRevision);
    }

    /// <summary>
    /// Binds a client network sync receiver so 8 km L2 block summaries
    /// (<see cref="DestructionClientSync.BlockSummarySynced"/>) update distant L2 block masks
    /// and hide destroyed L2 church towers before L0/L1 cells stream in (spec 0022 D5.1).
    /// </summary>
    public void SetDestructionSync(DestructionClientSync? sync)
    {
        if (ReferenceEquals(_destructionSync, sync))
        {
            return;
        }

        if (_destructionSync is not null)
        {
            _destructionSync.BlockSummarySynced -= OnDestructionBlockSummarySynced;
        }

        _destructionSync = sync;
        if (_destructionSync is null)
        {
            return;
        }

        _blockMaskScratch ??= new byte[StructureBlockDamageMask.MaskByteCount];
        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        _destructionSync.BlockSummarySynced += OnDestructionBlockSummarySynced;

        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind != Kind.Block || resident.BlockBatches is null)
            {
                continue;
            }

            (int bx, int by) = Unkey(key);
            if (_destructionSync.BlockSummaries.ContainsKey(StructureIdentity.PackCellKey(bx, by)))
            {
                EnqueueDirtyBlock(bx, by, key);
            }
        }
    }

    private void OnDestructionCellUpdated(int cellX, int cellY, uint rev)
    {
        long key = Key(Kind.Cell, cellX, cellY);
        if (_resident.ContainsKey(key) || JobPending(key))
        {
            EnqueueDirtyCell(cellX, cellY, key);
        }

        StructureBlockDamageMask.CellToBlock(cellX, cellY, out int bx, out int by, out _, out _);
        long bKey = Key(Kind.Block, bx, by);
        if (_resident.ContainsKey(bKey) || JobPending(bKey))
        {
            EnqueueDirtyBlock(bx, by, bKey);
        }
    }

    private void OnDestructionBlockSummarySynced(NetStructureBlockSummary summary)
    {
        long bKey = Key(Kind.Block, summary.BlockX, summary.BlockY);
        if (_resident.ContainsKey(bKey) || JobPending(bKey))
        {
            EnqueueDirtyBlock(summary.BlockX, summary.BlockY, bKey);
        }
    }

    private void OnDestructionLandmarksUpdated(uint rev)
    {
        if (_destructionState is null || !_enabled)
        {
            return;
        }

        foreach (Landmark landmark in _landmarks)
        {
            if (DestructionConfig.IsDeferredStructureKind(landmark.Kind))
            {
                continue;
            }

            if (landmark.Built)
            {
                BuildingDamageFlags flags = _destructionState.GetLandmarkFlags(landmark.Key);
                byte scorch = StructureDestructionMapping.QuantizeScorch(
                    StructureDestructionMapping.ScorchFactor(flags));
                if (flags.Stage == landmark.AppliedStage
                    && scorch == landmark.AppliedScorch
                    && flags.BreachVariant == landmark.AppliedBreach)
                {
                    continue;
                }

                ResetLandmarkVisual(landmark);
                double distance = DistanceToFocus(landmark.Centre);
                if (distance <= landmark.BuildRadius + 4000.0)
                {
                    QueueOrPrefetchLandmark(landmark, distance);
                }
            }
            else if (landmark.LoadInProgress || landmark.LoadReady)
            {
                double distance = DistanceToFocus(landmark.Centre);
                if (distance <= landmark.BuildRadius + 4000.0)
                {
                    QueueOrPrefetchLandmark(landmark, distance);
                }
            }
        }
    }

    private void EnqueueDirtyCell(int cellX, int cellY, long key)
    {
        if (_dirtyDamageSet.Add(key))
        {
            _dirtyDamageQueue.Enqueue((cellX, cellY, key));
        }
    }

    private void EnqueueDirtyBlock(int blockX, int blockY, long key)
    {
        if (_dirtyBlockSet.Add(key))
        {
            _dirtyBlockQueue.Enqueue((blockX, blockY, key));
        }
    }

    public void SetQualityDetailScale(double detailScale, bool allowShadows)
    {
        double clamped = Math.Clamp(detailScale, 0.25, 2.0);
        bool scaleChanged = Math.Abs(clamped - _qualityDetailScale) > 1e-3;
        bool shadowsChanged = allowShadows != _qualityAllowShadows;
        _qualityDetailScale = clamped;
        _qualityAllowShadows = allowShadows;
        if (!_enabled || (!scaleChanged && !shadowsChanged))
        {
            return;
        }

        if (shadowsChanged)
        {
            UpdateShadows();
        }

        if (scaleChanged)
        {
            RefreshVisibilityRanges(updateFadeAndBegin: true);
            if (!double.IsNaN(_focusEast) && !double.IsNaN(_focusNorth))
            {
                ApplyFocus(_focusEast, _focusNorth, immediate: false);
            }
        }
    }

    /// <summary>
    /// Updates the resident set around an absolute east/north position. With
    /// <paramref name="immediate"/> everything in range is loaded and finished
    /// synchronously (spawn, snapshots); otherwise work streams across frames.
    /// </summary>
    public void SetFocus(double east, double north, bool immediate = false)
    {
        if (!_enabled)
        {
            return;
        }

        double dx = east - _focusEast, dy = north - _focusNorth;
        if (!immediate && dx * dx + dy * dy < RefocusDistance * RefocusDistance)
        {
            return;
        }

        ApplyFocus(east, north, immediate);
    }

    private void ApplyFocus(double east, double north, bool immediate)
    {
        _focusEast = east;
        _focusNorth = north;
        if (TryGetCameraAgl(out float agl) && float.IsFinite(agl))
        {
            _currentAgl = agl;
            _hasCameraAgl = true;
        }

        UnloadOutside();
        _wantedScratch.Clear();
        Collect(Kind.Cell, _cellCatalog, _cellSize, EffectiveCellLoadRadius, _wantedScratch);
        Collect(Kind.Block, _blockCatalog, _blockSize, EffectiveBlockLoadRadius, _wantedScratch);
        _wantedScratch.Sort((a, b) => a.Distance.CompareTo(b.Distance));
        foreach ((_, Request request, long key) in _wantedScratch)
        {
            if (immediate)
            {
                Decoded decoded = Decode(request);
                var job = StartJob(decoded, key);
                if (job is not null)
                {
                    while (!StepJob(job, double.MaxValue))
                    {
                    }
                }
                else
                {
                    ReturnDecodedBuffers(decoded);
                }

                continue;
            }

            _requested.TryGetValue(key, out int pending);
            _requested[key] = pending + 1;
            _requests.Add(request);
        }

        UpdateShadows();
        UpdateOpaqueMaterials();
        RefreshLandmarks(immediate);
        if (immediate)
        {
            long immStart = Stopwatch.GetTimestamp();
            ProcessDirtyDamageQueue(immStart, double.MaxValue);
            ProcessDirtyBlockQueue(immStart, double.MaxValue);
        }
        _ownedDamageFx?.SetFocus(east, north);
    }

    public override void _Process(double delta)
    {
        if (!_enabled)
        {
            return;
        }

        if (_landmarkPrewarmMesh is not null && --_landmarkPrewarmFramesLeft <= 0)
        {
            _landmarkPrewarmMesh.QueueFree();
            _landmarkPrewarmMesh = null;
        }

        UpdateNightBlackout();
        if (TryGetCameraAgl(out float agl)
            && float.IsFinite(agl)
            && (!_hasCameraAgl || MathF.Abs(agl - _currentAgl) > AglRefreshThresholdMeters))
        {
            bool changed = MathF.Abs(agl - _currentAgl) > 1.0f;
            _currentAgl = agl;
            _hasCameraAgl = true;
            if (changed)
            {
                RefreshVisibilityRanges(updateFadeAndBegin: false);
            }
        }
        long start = Stopwatch.GetTimestamp();
        TimeSpan pauseAtStart = GC.GetTotalPauseDuration();
        UpdateSilhouettes();

        while (_results.TryDequeue(out Decoded? decoded))
        {
            long key = Key(decoded.Request.Kind, decoded.Request.X, decoded.Request.Y);
            if (!_requested.TryGetValue(key, out int pending))
            {
                ReturnDecodedBuffers(decoded);
                continue;   // unloaded or superseded while decoding
            }

            if (pending <= 1)
            {
                _requested.Remove(key);
            }
            else
            {
                _requested[key] = pending - 1;
            }

            Job? job = StartJob(decoded, key);
            if (job is not null)
            {
                _jobs.Enqueue(job);
            }
            else
            {
                ReturnDecodedBuffers(decoded);
            }
        }

        // Stream-stall: draw this frame's work from the shared per-frame budget so the
        // structure streamer cannot add to a frame the terrain/far streamers already
        // filled (the per-subsystem budgets used to sum past 16.7 ms after a spawn).
        double budget = StreamBudget.Clamp(BudgetMilliseconds);
        bool worked = _jobs.Count > 0;
        PollLoadingLandmarks();
        // One landmark per frame at most (ready async GLB first, then procedural),
        // logged like a cell job so a slow landmark cannot hide behind the budget.
        bool committedLandmark = false;
        while (_readyLandmarks.Count > 0 && Elapsed(start) < budget)
        {
            Landmark landmark = _readyLandmarks[0];
            _readyLandmarks.RemoveAt(0);
            PackedScene? scene = landmark.LoadedScene;
            string? loadedPath = landmark.RequestedPath;
            landmark.LoadReady = false;
            landmark.LoadedScene = null;
            landmark.RequestedPath = null;

            double distance = DistanceToFocus(landmark.Centre);
            if (landmark.Built || distance > landmark.BuildRadius + 6000.0)
            {
                continue;
            }

            if (TryResolveAuthoredGlbTarget(landmark, out LandmarkVisualMode targetMode, out string? currentPath, out _)
                && currentPath is not null)
            {
                if (string.Equals(loadedPath, currentPath, StringComparison.Ordinal) && scene is not null)
                {
                    BuildLandmark(landmark, scene, allowSyncLoad: false);
                    committedLandmark = true;
                    worked = true;
                    break;
                }

                if (!_failedModelPaths.Contains(currentPath))
                {
                    RequestLandmarkGlbAsync(landmark, currentPath, targetMode);
                    continue;
                }
            }

            if (distance <= landmark.BuildRadius && !landmark.Queued)
            {
                landmark.Queued = true;
                _pendingLandmarks.Enqueue(landmark);
            }
        }

        while (!committedLandmark && _pendingLandmarks.Count > 0 && Elapsed(start) < budget)
        {
            Landmark landmark = _pendingLandmarks.Peek();
            if (!landmark.Queued || landmark.Built || landmark.LoadInProgress || landmark.LoadReady
                || DistanceToFocus(landmark.Centre) > landmark.BuildRadius + 2000.0)
            {
                _pendingLandmarks.Dequeue();
                landmark.Queued = false;
                continue;
            }

            _pendingLandmarks.Dequeue();
            landmark.Queued = false;
            BuildLandmark(landmark, preloadedScene: null, allowSyncLoad: false);
            worked = true;
            break;
        }

        while (_jobs.Count > 0)
        {
            double spent = Elapsed(start);
            if (spent >= budget)
            {
                break;
            }

            Job job = _jobs.Peek();
            if (StepJob(job, budget - spent))
            {
                _jobs.Dequeue();
            }
        }

        if (_dirtyDamageQueue.Count > 0 && Elapsed(start) < budget)
        {
            if (ProcessDirtyDamageQueue(start, budget))
            {
                worked = true;
            }
        }

        if (_dirtyBlockQueue.Count > 0 && Elapsed(start) < budget)
        {
            if (ProcessDirtyBlockQueue(start, budget))
            {
                worked = true;
            }
        }

        // Runtime collections stop every thread, not just this call. Subtract the
        // pause that happened inside this frame so the budget measures streamer
        // work rather than a global GC hitch (spec 0009 step 16c).
        double pause = (GC.GetTotalPauseDuration() - pauseAtStart).TotalMilliseconds;
        double frame = Math.Max(0.0, Elapsed(start) - pause);
        StreamBudget.Consume(frame);
        PerfTrace.AddStruct(frame);
        if (worked)
        {
            WorkFrames++;
            _workMilliseconds += frame;
        }

        if (frame > WorstCommitMilliseconds)
        {
            WorstCommitMilliseconds = frame;
        }
    }

    // ------------------------------------------------------------------ loading

    private void Collect(Kind kind, CompactStructureCatalog catalog, double size,
        double radius, List<(double, Request, long)> wanted)
    {
        bool isBlock = kind == Kind.Block;
        int x0 = (int)Math.Floor((_focusEast - radius) / size);
        int x1 = (int)Math.Floor((_focusEast + radius) / size);
        int y0 = (int)Math.Floor((_focusNorth - radius) / size);
        int y1 = (int)Math.Floor((_focusNorth + radius) / size);
        for (int y = y0; y <= y1; y++)
        {
            for (int x = x0; x <= x1; x++)
            {
                long key = Key(kind, x, y);
                if (!catalog.TryGetEntries(key, out ReadOnlySpan<CompactStructureCatalog.EntryRef> entries)
                    || _resident.ContainsKey(key) || _requested.ContainsKey(key)
                    || JobPending(key))
                {
                    continue;
                }

                double distance = RectDistance(x, y, size);
                if (distance > radius)
                {
                    continue;
                }

                // A border cell has one entry per owning region; load them all
                // (each with its own palette). Interior cells still cost one.
                for (int i = 0; i < entries.Length; i++)
                {
                    ref readonly CompactStructureCatalog.EntryRef entry = ref entries[i];
                    Region region = _regions[entry.RegionIndex];
                    string relPath = catalog.ResolveRelativePath(in entry, isBlock);
                    wanted.Add((distance, new Request(kind, x, y,
                        $"{region.Directory}/{relPath}", region.Palette), key));
                }
            }
        }
    }

    private bool JobPending(long key)
    {
        foreach (Job job in _jobs)
        {
            if (job.Key == key)
            {
                return true;
            }
        }

        return false;
    }

    private void UnloadOutside()
    {
        _dropScratch.Clear();
        foreach ((long key, Resident resident) in _resident)
        {
            double radius = resident.Kind == Kind.Cell ? EffectiveCellLoadRadius : EffectiveBlockLoadRadius;
            double size = resident.Kind == Kind.Cell ? _cellSize : _blockSize;
            (int x, int y) = Unkey(key);
            if (RectDistance(x, y, size) > radius + UnloadHysteresis
                && !JobPending(key))
            {
                _dropScratch.Add(key);
            }
        }

        foreach (long key in _dropScratch)
        {
            Resident resident = _resident[key];
            resident.TrackedGeometries.Clear();
            if (resident.Batches is not null)
            {
                for (int i = 0; i < resident.Batches.Count; i++)
                {
                    CellGeometryBatch batch = resident.Batches[i];
                    if (batch.ExtrudedUv is not null)
                    {
                        ReturnVec2(batch.ExtrudedUv);
                        batch.ExtrudedUv = null;
                    }
                    if (batch.ExtrudedUv2 is not null)
                    {
                        ReturnVec2(batch.ExtrudedUv2);
                        batch.ExtrudedUv2 = null;
                    }
                    if (batch.ExtrudedColors is not null)
                    {
                        ReturnColor(batch.ExtrudedColors);
                        batch.ExtrudedColors = null;
                    }
                }
                resident.Batches.Clear();
                resident.Batches = null;
            }
            if (resident.BlockBatches is not null)
            {
                foreach (BlockGeometryBatch bb in resident.BlockBatches)
                {
                    bb.MaskTexture?.Dispose();
                    bb.MaskImage?.Dispose();
                    bb.DamagedMaterial?.Dispose();
                }
                resident.BlockBatches.Clear();
                resident.BlockBatches = null;
            }
            _dirtyDamageSet.Remove(key);
            _dirtyBlockSet.Remove(key);
            resident.Node.QueueFree();
            _resident.Remove(key);
            if (resident.Kind == Kind.Cell)
            {
                ResidentCells--;
                if (_roadsideCells.Remove(key) && DistanceToFocus(resident.Centre) <= 8_000.0)
                {
                    RoadsideRevision++;
                }
            }
            else
            {
                ResidentBlocks--;
                if (_roadsideBlocks.Remove(key) && DistanceToFocus(resident.Centre) <= 13_000.0)
                {
                    RoadsideRevision++;
                }
            }

            ResidentInstances -= resident.Instances;
            ResidentGeometryInstances -= resident.GeometryInstances;
            ResidentTrianglesInstanced -= resident.TrianglesInstanced;
            ResidentTrianglesBaked -= resident.TrianglesBaked;
            ResidentTrianglesNetwork -= resident.TrianglesNetwork;
        }

        // Pending work for cells that left the ring is discarded when it surfaces.
        _staleRequestsScratch.Clear();
        foreach ((long key, _) in _requested)
        {
            (int x, int y) = Unkey(key);
            bool isCell = (key & 1) == 0;
            double radius = isCell ? EffectiveCellLoadRadius : EffectiveBlockLoadRadius;
            if (RectDistance(x, y, isCell ? _cellSize : _blockSize) > radius + UnloadHysteresis)
            {
                _staleRequestsScratch.Add(key);
            }
        }

        foreach (long key in _staleRequestsScratch)
        {
            _requested.Remove(key);
        }
    }

    // --------------------------------------------------------------- landmarks

    /// <summary>
    /// Reads one region's landmark list (spec 0009 steps 13a/13b, union in spec
    /// 0010 P7). The file is written by build_structures.py next to manifest.json;
    /// a region without landmarks simply has no file.
    /// </summary>
    private static void LoadLandmarks(string directory, LandmarkPrecinctData? precinctData,
        HashSet<ulong> landmarkKeys, LandmarkPrecincts precincts,
        List<Landmark>? landmarks = null, PaletteSet? palette = null,
        Dictionary<string, bool>? existsCache = null)
    {
        string path = $"{directory}/landmarks.json";
        if (!FileAccess.FileExists(path))
        {
            return;
        }

        LandmarkFile? file;
        try
        {
            file = JsonSerializer.Deserialize<LandmarkFile>(
                FileAccess.GetFileAsString(path), Options);
        }
        catch (JsonException error)
        {
            GD.PushError($"Structures: landmark file unreadable: {error.Message}");
            return;
        }

        if (file is null)
        {
            return;
        }

        foreach (LandmarkEntry entry in file.Landmarks)
        {
            if (entry.Ring.Length < 3 || entry.Centre.Length < 2)
            {
                GD.PushWarning($"Structures: landmark {entry.Id} has no usable footprint");
                continue;
            }

            if (!landmarkKeys.Add(entry.Key))
            {
                GD.PushWarning($"Structures: landmark {entry.Id} is also in an earlier "
                               + "region; keeping the earlier one");
                continue;
            }

            var ring = new Vector2[entry.Ring.Length];
            bool valid = true;
            for (int i = 0; i < ring.Length; i++)
            {
                if (entry.Ring[i].Length < 2)
                {
                    valid = false;
                    break;
                }

                ring[i] = new Vector2(entry.Ring[i][0] - entry.Centre[0],
                    entry.Ring[i][1] - entry.Centre[1]);
            }

            if (!valid)
            {
                landmarkKeys.Remove(entry.Key);
                GD.PushWarning($"Structures: landmark {entry.Id} has a malformed ring");
                continue;
            }

            if (entry.Model is { } model && precinctData is not null && ValidModelPlacement(model)
                && precinctData.Polygons.TryGetValue(model.Id, out Vector2[]? polygon) && polygon is not null
                && LandmarkResourceExists($"res://assets/landmarks/{model.Id}.glb", existsCache))
            {
                double angle = (90.0 - model.Heading) * DeterministicMath.DegToRad;
                double c = DeterministicMath.Cos(angle), s = DeterministicMath.Sin(angle);
                double e = (double)entry.Centre[0] + model.Offset[0];
                double n = (double)entry.Centre[1] + model.Offset[1];
                var precinct = new (double E, double N)[polygon.Length];
                for (int i = 0; i < precinct.Length; i++)
                {
                    double x = polygon[i].X * model.Size[0];
                    double y = polygon[i].Y * model.Size[1];
                    precinct[i] = (e + x * c - y * s, n + x * s + y * c);
                }
                if (!precincts.Add(precinct))
                    GD.PushWarning($"Structures: landmark {entry.Id} has an invalid precinct");
            }

            if (landmarks is null || palette is null)
                continue;

            landmarks.Add(new Landmark
            {
                Key = entry.Key,
                Id = entry.Id,
                Kind = entry.Kind,
                Model = entry.Model,
                GroundFit = entry.GroundFit ?? "",
                Style = entry.Style,
                Height = entry.HeightMeters,
                WestTowersMeters = entry.WestTowersMeters,
                CrossingMeters = entry.CrossingMeters,
                CrossingSpire = entry.CrossingSpire ?? true,
                WestSpire = entry.WestSpire ?? true,
                WestTowerSide = entry.WestTowerSide ?? "both",
                CrossingDome = entry.CrossingDome ?? false,
                KeepMeters = entry.KeepMeters,
                ChimneyMeters = entry.ChimneyMeters,
                WidthMeters = entry.WidthMeters,
                ShaftMeters = entry.ShaftMeters,
                Top = entry.Top ?? "spire",
                UpstreamDegrees = entry.Params?.UpstreamDeg,
                Spans = entry.Params?.Spans ?? 1,
                Towers = entry.Params?.Towers ?? 0,
                TowerMeters = entry.TowersMeters,
                RoofMeters = entry.Params?.RoofMeters,
                Bays = entry.Params?.Bays ?? 0,
                WaterDegrees = entry.Params?.WaterDeg,
                Centre = new Vector2(entry.Centre[0], entry.Centre[1]),
                Ring = ring,
                Chimneys = entry.Params?.Chimneys ?? 2,
                Palette = palette,
            });
        }

        if (landmarks is not null)
            GD.Print($"Structures: {file.Landmarks.Count} landmark(s) from {directory}");
    }

    internal static LandmarkPrecincts LoadObstaclePrecincts(StructureWorldBounds? bounds = null)
    {
        var precincts = new LandmarkPrecincts();
        LandmarkPrecinctData? data = LandmarkPrecinctData.Load();
        if (data is null || data.Polygons.Count == 0)
            return precincts;

        var keys = new HashSet<ulong>();
        var existsCache = new Dictionary<string, bool>(StringComparer.Ordinal);
        List<string> directories = _orderedDirectoriesHandoff
            ?? OrderBundles(DiscoverBundles(bounds)).ConvertAll(bundle => bundle.Directory);
        _orderedDirectoriesHandoff = null;
        foreach (string directory in directories)
            LoadLandmarks(directory, data, keys, precincts, existsCache: existsCache);
        return precincts;
    }

    // One-shot: set by Build, consumed by the next LoadObstaclePrecincts (same load).
    private static List<string>? _orderedDirectoriesHandoff;

    private static bool LandmarkResourceExists(string path, Dictionary<string, bool>? cache)
    {
        if (cache is not null && cache.TryGetValue(path, out bool exists))
        {
            return exists;
        }

        exists = ResourceLoader.Exists(path, "PackedScene");
        if (cache is not null)
        {
            cache[path] = exists;
        }

        return exists;
    }

    private bool LandmarkResourceExists(string path) =>
        LandmarkResourceExists(path, _landmarkExistsCache);

    private bool TryResolveAuthoredGlbTarget(
        Landmark landmark,
        out LandmarkVisualMode visualMode,
        out string? glbPath,
        out bool invalidOrMissingModel)
    {
        invalidOrMissingModel = false;
        BuildingDamageFlags dmgFlags = _destructionState is not null
            && !DestructionConfig.IsDeferredStructureKind(landmark.Kind)
            ? _destructionState.GetLandmarkFlags(landmark.Key)
            : BuildingDamageFlags.Intact;

        bool hasRuinGlb = landmark.Model is { } m
            && LandmarkResourceExists($"res://assets/landmarks/{m.Id}_ruin.glb");
        visualMode = LandmarkDamageSelector.SelectVisualMode(
            landmark.Kind, landmark.Model is not null, hasRuinGlb, dmgFlags.Stage);

        if (landmark.Model is not { } model
            || (visualMode is not (LandmarkVisualMode.AuthoredIntact
                or LandmarkVisualMode.AuthoredScorched
                or LandmarkVisualMode.AuthoredRuinGlb)))
        {
            glbPath = null;
            return false;
        }

        if (!ValidModelPlacement(model))
        {
            invalidOrMissingModel = true;
            glbPath = null;
            return false;
        }

        string candidate = visualMode == LandmarkVisualMode.AuthoredRuinGlb
            ? $"res://assets/landmarks/{model.Id}_ruin.glb"
            : $"res://assets/landmarks/{model.Id}.glb";
        if (!LandmarkResourceExists(candidate))
        {
            invalidOrMissingModel = true;
            glbPath = candidate;
            return false;
        }

        glbPath = candidate;
        return true;
    }

    private void ClearLandmarkAsyncState(Landmark landmark)
    {
        if (landmark.LoadInProgress)
        {
            _loadingLandmarks.Remove(landmark);
        }

        if (landmark.LoadReady)
        {
            _readyLandmarks.Remove(landmark);
        }

        landmark.LoadInProgress = false;
        landmark.LoadReady = false;
        landmark.LoadedScene = null;
        landmark.RequestedPath = null;
    }

    private void QueueOrPrefetchLandmark(Landmark landmark, double distance)
    {
        if (landmark.Built)
        {
            return;
        }

        if (TryResolveAuthoredGlbTarget(landmark, out LandmarkVisualMode visualMode, out string? glbPath, out bool invalidOrMissingModel)
            && glbPath is not null
            && !_failedModelPaths.Contains(glbPath))
        {
            if (landmark.LoadInProgress)
            {
                if (string.Equals(landmark.RequestedPath, glbPath, StringComparison.Ordinal))
                {
                    return;
                }

                ClearLandmarkAsyncState(landmark);
            }
            else if (landmark.LoadReady)
            {
                if (string.Equals(landmark.RequestedPath, glbPath, StringComparison.Ordinal)
                    && landmark.LoadedScene is not null)
                {
                    return;
                }

                ClearLandmarkAsyncState(landmark);
            }

            landmark.Queued = false;
            RequestLandmarkGlbAsync(landmark, glbPath, visualMode);
            return;
        }

        if (invalidOrMissingModel)
        {
            if (glbPath is null)
            {
                if (_warnedInvalidPlacementLandmarks.Add(landmark.Id))
                {
                    GD.PushWarning($"Structures: landmark {landmark.Id} has invalid model placement; using recipe");
                }
            }
            else if (_failedModelPaths.Add(glbPath))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} model {glbPath} missing or invalid; using recipe");
            }
        }

        ClearLandmarkAsyncState(landmark);
        if (distance <= landmark.BuildRadius && !landmark.Queued)
        {
            landmark.Queued = true;
            _pendingLandmarks.Enqueue(landmark);
        }
    }

    private void EnsureLandmarkTerrainWarmup(Landmark landmark)
    {
        if (Volatile.Read(ref landmark.TerrainWarmed) || landmark.TerrainWarmQueued)
        {
            return;
        }

        if (_worker is null || !_worker.IsAlive || _requests.IsAddingCompleted)
        {
            Volatile.Write(ref landmark.TerrainWarmed, true);
            return;
        }

        landmark.TerrainWarmQueued = true;
        _requests.Add(new Request(Kind.Cell, 0, 0, "", WarmLandmark: landmark));
    }

    private bool IsLandmarkTerrainReady(Landmark landmark) =>
        Volatile.Read(ref landmark.TerrainWarmed) || _worker is null || !_worker.IsAlive;

    private void WarmLandmarkTerrain(Landmark landmark)
    {
        try
        {
            if (landmark.Model is { } model && ValidModelPlacement(model))
            {
                _map.HeightAt(
                    landmark.Centre.X + model.Offset[0],
                    landmark.Centre.Y + model.Offset[1]);
            }
            else
            {
                _map.HeightAt(landmark.Centre.X, landmark.Centre.Y);
            }

            if (landmark.GroundFit == "max_skirt" || landmark.Model is null)
            {
                for (int i = 0; i < landmark.Ring.Length; i++)
                {
                    Vector2 point = landmark.Ring[i];
                    _map.HeightAt(landmark.Centre.X + point.X, landmark.Centre.Y + point.Y);
                }
            }
        }
        finally
        {
            Volatile.Write(ref landmark.TerrainWarmed, true);
        }
    }

    private void RequestLandmarkGlbAsync(Landmark landmark, string path, LandmarkVisualMode visualMode)
    {
        EnsureLandmarkTerrainWarmup(landmark);

        for (int i = 0; i < _readyLandmarks.Count; i++)
        {
            Landmark ready = _readyLandmarks[i];
            if (string.Equals(ready.RequestedPath, path, StringComparison.Ordinal)
                && ready.LoadedScene is { } alreadyReady)
            {
                landmark.RequestedPath = path;
                landmark.RequestedVisualMode = visualMode;
                landmark.LoadedScene = alreadyReady;
                if (IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    landmark.LoadInProgress = true;
                    _loadingLandmarks.Add(landmark);
                }
                return;
            }
        }

        for (int i = 0; i < _loadingLandmarks.Count; i++)
        {
            Landmark loading = _loadingLandmarks[i];
            if (string.Equals(loading.RequestedPath, path, StringComparison.Ordinal))
            {
                landmark.RequestedPath = path;
                landmark.RequestedVisualMode = visualMode;
                landmark.LoadedScene = loading.LoadedScene;
                if (landmark.LoadedScene is not null && IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    landmark.LoadInProgress = true;
                    _loadingLandmarks.Add(landmark);
                }
                return;
            }
        }

        ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
        if (status == ResourceLoader.ThreadLoadStatus.Loaded)
        {
            if (ResourceLoader.LoadThreadedGet(path) is PackedScene scene)
            {
                landmark.RequestedPath = path;
                landmark.RequestedVisualMode = visualMode;
                landmark.LoadedScene = scene;
                if (IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    landmark.LoadInProgress = true;
                    _loadingLandmarks.Add(landmark);
                }
                return;
            }

            if (_failedModelPaths.Add(path))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} model {path} loaded null/non-PackedScene; using recipe");
            }

            if (DistanceToFocus(landmark.Centre) <= landmark.BuildRadius && !landmark.Queued)
            {
                landmark.Queued = true;
                _pendingLandmarks.Enqueue(landmark);
            }

            return;
        }

        if (status == ResourceLoader.ThreadLoadStatus.InProgress)
        {
            landmark.RequestedPath = path;
            landmark.RequestedVisualMode = visualMode;
            landmark.LoadInProgress = true;
            _loadingLandmarks.Add(landmark);
            return;
        }

        Error err = ResourceLoader.LoadThreadedRequest(
            path, "PackedScene", useSubThreads: false, ResourceLoader.CacheMode.Reuse);
        if (err == Error.Ok)
        {
            landmark.RequestedPath = path;
            landmark.RequestedVisualMode = visualMode;
            landmark.LoadInProgress = true;
            _loadingLandmarks.Add(landmark);
            return;
        }

        if (_failedModelPaths.Add(path))
        {
            GD.PushWarning($"Structures: landmark {landmark.Id} async load request failed for {path} ({err}); using recipe");
        }

        if (DistanceToFocus(landmark.Centre) <= landmark.BuildRadius && !landmark.Queued)
        {
            landmark.Queued = true;
            _pendingLandmarks.Enqueue(landmark);
        }
    }

    private void PollLoadingLandmarks()
    {
        if (_loadingLandmarks.Count == 0)
        {
            return;
        }

        _pollCache.Clear();
        int write = 0;
        for (int i = 0; i < _loadingLandmarks.Count; i++)
        {
            Landmark landmark = _loadingLandmarks[i];
            string? path = landmark.RequestedPath;
            double distance = DistanceToFocus(landmark.Centre);
            if (landmark.Built || !landmark.LoadInProgress || path is null
                || distance > landmark.BuildRadius + 6000.0)
            {
                landmark.LoadInProgress = false;
                landmark.LoadedScene = null;
                landmark.RequestedPath = null;
                continue;
            }

            if (!TryResolveAuthoredGlbTarget(landmark, out LandmarkVisualMode targetMode, out string? targetPath, out _)
                || targetPath is null
                || _failedModelPaths.Contains(targetPath))
            {
                landmark.LoadInProgress = false;
                landmark.LoadedScene = null;
                landmark.RequestedPath = null;
                if (distance <= landmark.BuildRadius && !landmark.Queued)
                {
                    landmark.Queued = true;
                    _pendingLandmarks.Enqueue(landmark);
                }

                continue;
            }

            if (!string.Equals(targetPath, path, StringComparison.Ordinal))
            {
                landmark.LoadInProgress = false;
                landmark.LoadedScene = null;
                landmark.RequestedPath = null;
                _requeueLandmarks.Add((landmark, targetPath, targetMode));
                continue;
            }

            if (landmark.LoadedScene is not null)
            {
                if (IsLandmarkTerrainReady(landmark))
                {
                    landmark.LoadInProgress = false;
                    landmark.LoadReady = true;
                    _readyLandmarks.Add(landmark);
                }
                else
                {
                    _loadingLandmarks[write++] = landmark;
                }

                continue;
            }

            if (!_pollCache.TryGetValue(path, out var polled))
            {
                ResourceLoader.ThreadLoadStatus status = ResourceLoader.LoadThreadedGetStatus(path);
                PackedScene? loaded = null;
                if (status == ResourceLoader.ThreadLoadStatus.Loaded)
                {
                    loaded = ResourceLoader.LoadThreadedGet(path) as PackedScene;
                }

                polled = (status, loaded);
                _pollCache[path] = polled;
            }

            switch (polled.Status)
            {
                case ResourceLoader.ThreadLoadStatus.InProgress:
                    _loadingLandmarks[write++] = landmark;
                    break;

                case ResourceLoader.ThreadLoadStatus.Loaded when polled.Scene is not null:
                    landmark.LoadedScene = polled.Scene;
                    if (IsLandmarkTerrainReady(landmark))
                    {
                        landmark.LoadInProgress = false;
                        landmark.LoadReady = true;
                        _readyLandmarks.Add(landmark);
                    }
                    else
                    {
                        _loadingLandmarks[write++] = landmark;
                    }
                    break;

                case ResourceLoader.ThreadLoadStatus.Loaded:
                case ResourceLoader.ThreadLoadStatus.Failed:
                case ResourceLoader.ThreadLoadStatus.InvalidResource:
                default:
                    landmark.LoadInProgress = false;
                    landmark.RequestedPath = null;
                    if (_failedModelPaths.Add(path))
                    {
                        GD.PushWarning($"Structures: landmark {landmark.Id} model {path} failed async load ({polled.Status}); using recipe");
                    }

                    if (distance <= landmark.BuildRadius && !landmark.Queued)
                    {
                        landmark.Queued = true;
                        _pendingLandmarks.Enqueue(landmark);
                    }

                    break;
            }
        }

        if (write < _loadingLandmarks.Count)
        {
            _loadingLandmarks.RemoveRange(write, _loadingLandmarks.Count - write);
        }

        _pollCache.Clear();

        if (_requeueLandmarks.Count > 0)
        {
            for (int i = 0; i < _requeueLandmarks.Count; i++)
            {
                (Landmark landmark, string targetPath, LandmarkVisualMode targetMode) = _requeueLandmarks[i];
                RequestLandmarkGlbAsync(landmark, targetPath, targetMode);
            }

            _requeueLandmarks.Clear();
        }
    }

    /// <summary>
    /// Queues or prefetches landmarks within build range (or builds them now for
    /// a synchronous spawn/snapshot). Authored silhouettes must also load for
    /// distant starts.
    /// </summary>
    private void RefreshLandmarks(bool immediate)
    {
        foreach (Landmark landmark in _landmarks)
        {
            if (landmark.Built)
            {
                continue;
            }

            double distance = DistanceToFocus(landmark.Centre);
            if (immediate)
            {
                if (distance > landmark.BuildRadius)
                {
                    continue;
                }

                PackedScene? preloaded = null;
                if (landmark.LoadReady && landmark.LoadedScene is not null
                    && TryResolveAuthoredGlbTarget(landmark, out _, out string? currentPath, out _)
                    && string.Equals(landmark.RequestedPath, currentPath, StringComparison.Ordinal))
                {
                    preloaded = landmark.LoadedScene;
                }

                ClearLandmarkAsyncState(landmark);
                landmark.Queued = false;
                BuildLandmark(landmark, preloaded, allowSyncLoad: true);
                continue;
            }

            if (distance <= landmark.BuildRadius + 4000.0)
            {
                QueueOrPrefetchLandmark(landmark, distance);
            }
        }

        UpdateLandmarkShadows();
    }

    private void ResetLandmarkVisual(Landmark landmark)
    {
        ClearLandmarkAsyncState(landmark);
        landmark.Queued = false;

        if (landmark.HasSilhouette && landmark.Coarse is not null)
        {
            MeshInstance3D coarseRef = landmark.Coarse;
            _silhouettes.RemoveAll(s => ReferenceEquals(s.Mesh, coarseRef));
            landmark.HasSilhouette = false;
        }

        if (landmark.Node is not null)
        {
            landmark.Node.QueueFree();
            landmark.Node = null;
        }

        _landmarkBytes -= landmark.Bytes;
        ResidentGeometryInstances -= landmark.GeometryInstances;
        ResidentTrianglesBaked -= landmark.Triangles;

        landmark.Near = null;
        landmark.Mid = null;
        landmark.NearDeck = null;
        landmark.Coarse = null;
        landmark.CoarseDeck = null;
        landmark.GeometryInstances = 0;
        landmark.Triangles = 0;
        landmark.Bytes = 0;
        landmark.Built = false;
    }

    private void BuildLandmark(Landmark landmark, PackedScene? preloadedScene = null, bool allowSyncLoad = true)
    {
        if (landmark.Built)
        {
            return;
        }

        long start = Stopwatch.GetTimestamp();
        BuildingDamageFlags dmgFlags = _destructionState is not null
            && !DestructionConfig.IsDeferredStructureKind(landmark.Kind)
            ? _destructionState.GetLandmarkFlags(landmark.Key)
            : BuildingDamageFlags.Intact;
        float scorchF = StructureDestructionMapping.ScorchFactor(dmgFlags);
        landmark.AppliedStage = dmgFlags.Stage;
        landmark.AppliedScorch = StructureDestructionMapping.QuantizeScorch(scorchF);
        landmark.AppliedBreach = dmgFlags.BreachVariant;

        bool hasRuinGlb = landmark.Model is { } m
            && LandmarkResourceExists($"res://assets/landmarks/{m.Id}_ruin.glb");
        LandmarkVisualMode visualMode = LandmarkDamageSelector.SelectVisualMode(
            landmark.Kind, landmark.Model is not null, hasRuinGlb, dmgFlags.Stage);

        if (landmark.Model is { } model
            && (visualMode is LandmarkVisualMode.AuthoredIntact
                or LandmarkVisualMode.AuthoredScorched
                or LandmarkVisualMode.AuthoredRuinGlb)
            && TryBuildLandmarkModel(landmark, model, visualMode, scorchF, preloadedScene, allowSyncLoad))
        {
            return;
        }

        // Node origin: the lowest ground under the footprint (sampled at every
        // vertex and at most every 10 m along each edge) minus the wall footing.
        // Every element then grounds itself locally against the same sampler
        // (spec 0009 step 13b: the castle's north wall and keep used to sit under
        // the promontory because the whole landmark shared one base).
        float minGround = float.MaxValue;
        for (int i = 0; i < landmark.Ring.Length; i++)
        {
            Vector2 a = landmark.Ring[i];
            Vector2 b = landmark.Ring[(i + 1) % landmark.Ring.Length];
            int steps = Math.Max(1, Mathf.CeilToInt(a.DistanceTo(b) / 10.0f));
            for (int k = 0; k < steps; k++)
            {
                Vector2 point = a.Lerp(b, k / (float)steps);
                minGround = Math.Min(minGround, (float)_map.HeightAt(
                    landmark.Centre.X + point.X, landmark.Centre.Y + point.Y));
            }
        }

        if (minGround == float.MaxValue)
        {
            minGround = (float)_map.HeightAt(landmark.Centre.X, landmark.Centre.Y);
        }

        float baseY = minGround - LandmarkKit.WallFooting;
        Vector2 centre = landmark.Centre;
        LandmarkKit.GroundHeight ground = (east, north) =>
            (float)_map.HeightAt(centre.X + east, centre.Y + north) - baseY;
        Color palette = LandmarkColour(landmark);
        var parameters = new LandmarkKit.Params
        {
            Chimneys = landmark.Chimneys,
            WestTowersMeters = landmark.WestTowersMeters,
            CrossingMeters = landmark.CrossingMeters,
            CrossingSpire = landmark.CrossingSpire,
            WestSpire = landmark.WestSpire,
            WestTowerSide = landmark.WestTowerSide,
            CrossingDome = landmark.CrossingDome,
            KeepMeters = landmark.KeepMeters,
            ChimneyMeters = landmark.ChimneyMeters,
            WidthMeters = landmark.WidthMeters,
            ShaftMeters = landmark.ShaftMeters,
            Top = landmark.Top,
            UpstreamDegrees = landmark.UpstreamDegrees,
            Spans = landmark.Spans,
            Towers = landmark.Towers,
            TowerMeters = landmark.TowerMeters,
            RoofMeters = landmark.RoofMeters,
            Bays = landmark.Bays,
            WaterDegrees = landmark.WaterDegrees,
            Key = landmark.Key,
        };
        byte archIdx = DestructionConfig.ArchetypeIndexForName(landmark.Kind);
        float rubbleHeightM = _destructionState is not null
            ? (float)_destructionState.GetRubbleHeightM(archIdx)
            : 2.6f;
        DamageStage procStage = DestructionConfig.IsDeferredStructureKind(landmark.Kind)
            ? DamageStage.Intact
            : dmgFlags.Stage;
        var nearParts = new Dictionary<string, int>();
        var coarseParts = new Dictionary<string, int>();
        var nearDeck = new NetMesh(1024);
        var coarseDeck = new NetMesh(256);
        NetMesh near = LandmarkKit.Build(landmark.Kind, landmark.Ring, landmark.Height,
            landmark.Style, parameters, palette, coarse: false, ground, nearParts,
            nearDeck, procStage, dmgFlags.BreachVariant, rubbleHeightM);
        NetMesh coarse = LandmarkKit.Build(landmark.Kind, landmark.Ring, landmark.Height,
            landmark.Style, parameters, palette, coarse: true, ground, coarseParts,
            coarseDeck, procStage, dmgFlags.BreachVariant, rubbleHeightM);
        (float nearBottom, float nearTop) = Bounds(near);

        var node = new Node3D
        {
            Name = $"Landmark_{landmark.Id}",
            Position = new Vector3(landmark.Centre.X, baseY, -landmark.Centre.Y),
        };
        AddChild(node);
        Globe?.Place(node, centre.X, centre.Y, baseY);
        landmark.Node = node;
        bool shadows = DistanceToFocus(landmark.Centre) <= LandmarkShadowRadius;
        landmark.Near = MakeLandmarkMesh(node, "Near", near, landmark.Palette.BakedDoubleSidedMaterial,
            new Vector4(-2.0f, -1.0f, LandmarkNearFadeStart, LandmarkNearFadeEnd),
            0.0f, LandmarkNearRange, shadows);
        landmark.Coarse = MakeLandmarkMesh(node, "Far", coarse, landmark.Palette.BakedDoubleSidedMaterial,
            new Vector4(LandmarkNearFadeStart, LandmarkNearFadeEnd,
                LandmarkFarFadeStart, LandmarkFarFadeEnd),
            0.0f, LandmarkFarRange, false);
        // Bascule decks are road surfaces: network shader, same as StructureNetwork.
        landmark.NearDeck = MakeLandmarkMesh(node, "NearDeck", nearDeck,
            _networkMaterial,
            new Vector4(-2.0f, -1.0f, LandmarkNearFadeStart, LandmarkNearFadeEnd),
            0.0f, LandmarkNearRange, shadows);
        landmark.CoarseDeck = MakeLandmarkMesh(node, "FarDeck", coarseDeck,
            _networkMaterial,
            new Vector4(LandmarkNearFadeStart, LandmarkNearFadeEnd,
                LandmarkFarFadeStart, LandmarkFarFadeEnd),
            0.0f, LandmarkFarRange, false);

        landmark.GeometryInstances = (landmark.Near is null ? 0 : 1)
            + (landmark.Coarse is null ? 0 : 1)
            + (landmark.NearDeck is null ? 0 : 1)
            + (landmark.CoarseDeck is null ? 0 : 1);
        int nearTris = (near.Count + nearDeck.Count) / 3;
        int coarseTris = (coarse.Count + coarseDeck.Count) / 3;
        landmark.Triangles = nearTris + coarseTris;
        landmark.Bytes = (near.Count + coarse.Count + nearDeck.Count
            + coarseDeck.Count) * 44L;
        RecordLandmarkBuild(landmark);
        GD.Print($"Landmark {landmark.Id} ({landmark.Kind}/{landmark.Style}): "
                 + $"{nearTris} near + {coarseTris} coarse tris in "
                 + $"{Elapsed(start):0.00} ms, {nearBottom:0.0}-{nearTop:0.0} m over the base"
                 + $", base {baseY:0.0} m MSL");
        GD.Print($"  parts: {Describe(nearParts)}");
        GD.Print($"  coarse parts: {Describe(coarseParts)}");
    }

    private static bool ValidModelPlacement(LandmarkModel model) =>
        !string.IsNullOrEmpty(model.Id)
        && System.Text.RegularExpressions.Regex.IsMatch(model.Id, @"\A[a-z0-9-]+\z")
        && model.Size is [> 0, > 0] && Array.TrueForAll(model.Size, float.IsFinite)
        && model.Offset is [_, _] && Array.TrueForAll(model.Offset, float.IsFinite)
        && model.Heading >= 0 && model.Heading < 360;

    private bool TryBuildLandmarkModel(
        Landmark landmark,
        LandmarkModel model,
        LandmarkVisualMode visualMode,
        float scorchFactor,
        PackedScene? preloadedScene = null,
        bool allowSyncLoad = true)
    {
        if (!ValidModelPlacement(model))
        {
            if (_warnedInvalidPlacementLandmarks.Add(landmark.Id))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} has invalid model placement; using recipe");
            }

            return false;
        }

        // ResourceLoader (not FileAccess) resolves imported GLBs in exported PCKs.
        string path = visualMode == LandmarkVisualMode.AuthoredRuinGlb
            ? $"res://assets/landmarks/{model.Id}_ruin.glb"
            : $"res://assets/landmarks/{model.Id}.glb";
        PackedScene? scene = preloadedScene;
        if (scene is null)
        {
            if (!allowSyncLoad)
            {
                if (!LandmarkResourceExists(path) && _failedModelPaths.Add(path))
                {
                    GD.PushWarning($"Structures: landmark {landmark.Id} model {path} missing or invalid; using recipe");
                }

                return false;
            }

            scene = LandmarkResourceExists(path)
                ? ResourceLoader.Load<PackedScene>(path)
                : null;
        }

        Node3D? root = scene?.Instantiate<Node3D>();
        Node3D? grade = root?.GetNodeOrNull<Node3D>("Grade");
        if (root is null
            || root.GetChildCount() != (grade is null ? 3 : 4)
            || root.GetNodeOrNull<MeshInstance3D>("LOD0") is not { Mesh: ArrayMesh nearMesh } near
            || root.GetNodeOrNull<MeshInstance3D>("LOD1") is not { Mesh: ArrayMesh midMesh } mid
            || root.GetNodeOrNull<MeshInstance3D>("LOD2") is not { Mesh: ArrayMesh farMesh } far)
        {
            root?.Free();
            if (_failedModelPaths.Add(path))
            {
                GD.PushWarning($"Structures: landmark {landmark.Id} model {path} missing or invalid; using recipe");
            }

            return false;
        }

        root.Name = $"Landmark_{landmark.Id}";
        root.Position = new Vector3(landmark.Centre.X + model.Offset[0], 0,
            -landmark.Centre.Y - model.Offset[1]);
        root.RotationDegrees = new Vector3(0, 90 - model.Heading, 0);
        root.Scale = new Vector3(model.Size[0], 1, model.Size[1]);
        // A rigid model should meet the terrain at its main entrance or foot,
        // not at an unrelated terrain extremum elsewhere in the ring. The
        // `max_skirt` opt-in (spec 0010 Belarus round 3) instead seats the
        // grade plane at the highest terrain under the footprint ring and
        // hangs an earth skirt down to the terrain, so relief cannot bury a
        // long fortress ring (Brest) or float one end over a pond shore
        // (Nesvizh).
        Vector3 contact = root.Transform * (grade?.Position ?? Vector3.Zero);
        float groundY = (float)_map.HeightAt(contact.X, -contact.Z);
        if (landmark.GroundFit == "max_skirt")
        {
            float maxGround = float.MinValue;
            for (int i = 0; i < landmark.Ring.Length; i++)
            {
                Vector2 a = landmark.Ring[i];
                Vector2 b = landmark.Ring[(i + 1) % landmark.Ring.Length];
                int steps = Math.Max(1, Mathf.CeilToInt(a.DistanceTo(b) / 5.0f));
                for (int k = 0; k < steps; k++)
                {
                    Vector2 point = a.Lerp(b, k / (float)steps);
                    maxGround = Math.Max(maxGround, (float)_map.HeightAt(
                        landmark.Centre.X + point.X, landmark.Centre.Y + point.Y));
                }
            }

            if (maxGround > float.MinValue)
                groundY = maxGround;
        }

        root.Position += Vector3.Up * (groundY - contact.Y);
        // The skirt is built in the model's pre-globe local space so it
        // follows the floating-origin rebase with its parent.
        Transform3D modelFrame = root.Transform;

        const float midBegin = 1000.0f;
        near.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        mid.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        far.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        ConfigureModelLod(near, 0, midBegin);
        ConfigureModelLod(mid, midBegin, LandmarkNearFadeEnd);
        ConfigureModelLod(far, LandmarkNearFadeEnd, LandmarkFarFadeEnd);
        far.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        ApplyLandmarkMaterials(near, nearMesh, farContrast: false);
        ApplyLandmarkMaterials(mid, midMesh, farContrast: false);
        ApplyLandmarkMaterials(far, farMesh, farContrast: true);
        if (visualMode == LandmarkVisualMode.AuthoredScorched && scorchFactor > 0.001f)
        {
            ApplyModelScorchMaterials(near, nearMesh, scorchFactor);
            ApplyModelScorchMaterials(mid, midMesh, scorchFactor);
            ApplyModelScorchMaterials(far, farMesh, scorchFactor);
        }
        AddChild(root);
        if (Globe is { } globe)
        {
            Transform3D source = root.Transform;
            globe.Place(root, source.Origin.X, -source.Origin.Z, source.Origin.Y, modelBasis: source.Basis);
        }
        if (_landmarkData is not null && _landmarkData.Silhouettes.TryGetValue(model.Id, out var profile))
        {
            float farHeight = farMesh.GetAabb().End.Y;
            if (profile.IsFinite() && profile.X > 0 && profile.Y >= 1
                && float.IsFinite(farHeight) && farHeight > 0)
            {
                _silhouettes.Add((far, profile.X, farHeight, profile.Y));
                landmark.HasSilhouette = true;
            }
            else
            {
                GD.PushWarning($"Structures: landmark {model.Id} has an invalid silhouette profile");
            }
        }
        landmark.Node = root;
        landmark.Near = near;
        landmark.Mid = mid;
        landmark.Coarse = far;
        landmark.GeometryInstances = 3;
        foreach (ArrayMesh mesh in new[] { nearMesh, midMesh, farMesh })
        {
            for (int i = 0; i < mesh.GetSurfaceCount(); i++)
            {
                int vertices = mesh.SurfaceGetArrayLen(i);
                int indices = mesh.SurfaceGetArrayIndexLen(i);
                landmark.Triangles += (indices > 0 ? indices : vertices) / 3;
                landmark.Bytes += vertices * 32L + Math.Max(0, indices) * 4L;
            }
        }
        if (landmark.GroundFit == "max_skirt")
            BuildLandmarkSkirt(landmark, root, modelFrame, groundY);
        RecordLandmarkBuild(landmark);
        GD.Print($"Landmark {landmark.Id} (authored {model.Id}): {landmark.Triangles} resident tris, "
                 + $"base {groundY:0.0} m MSL");
        return true;
    }

    /// <summary>
    /// Earth curtain for <c>ground_fit = "max_skirt"</c> landmarks (spec 0010
    /// Belarus round 3). The grade plane is seated at the highest terrain under
    /// the footprint ring; this hangs a vertical skirt from that plane down to
    /// the terrain (minus a burying margin) around the whole ring, so no
    /// stretch of relief opens a gap under the model. Vertices are expressed in
    /// the model's pre-globe local space, so the skirt follows the
    /// floating-origin rebase with its parent. No shadows; a few hundred
    /// triangles at most.
    /// </summary>
    private void BuildLandmarkSkirt(Landmark landmark, Node3D root,
        Transform3D frame, float gradeY)
    {
        const float buryMargin = 0.25f;
        int count = landmark.Ring.Length;
        if (count < 3)
            return;

        // Ring samples every ~5 m in the pre-globe world frame.
        var top = new List<Vector3>(count * 4);
        var bottom = new List<Vector3>(count * 4);
        for (int i = 0; i < count; i++)
        {
            Vector2 a = landmark.Ring[i];
            Vector2 b = landmark.Ring[(i + 1) % count];
            int steps = Math.Max(1, Mathf.CeilToInt(a.DistanceTo(b) / 5.0f));
            for (int k = 0; k < steps; k++)
            {
                Vector2 point = a.Lerp(b, k / (float)steps);
                float east = landmark.Centre.X + point.X;
                float north = landmark.Centre.Y + point.Y;
                float ground = (float)_map.HeightAt(east, north) - buryMargin;
                top.Add(frame.AffineInverse() * new Vector3(east, gradeY, -north));
                bottom.Add(frame.AffineInverse() * new Vector3(east, ground, -north));
            }
        }

        // Vertical curtain with outward horizontal normals (average of the
        // adjacent edge normals, flipped away from the local centroid).
        Vector2 centroid = Vector2.Zero;
        foreach (Vector3 vertex in top)
            centroid += new Vector2(vertex.X, vertex.Z);
        centroid /= top.Count;
        var edgeNormals = new Vector3[top.Count];
        for (int i = 0; i < top.Count; i++)
        {
            Vector3 d = top[(i + 1) % top.Count] - top[i];
            Vector3 n = new(d.Z, 0, -d.X);
            Vector3 radial = new(top[i].X - centroid.X, 0, top[i].Z - centroid.Y);
            if (n.LengthSquared() < 1e-8f)
                n = radial;
            if (n.Dot(radial) < 0)
                n = -n;
            edgeNormals[i] = n.LengthSquared() > 1e-8f ? n.Normalized() : new Vector3(1, 0, 0);
        }
        var vertexNormals = new Vector3[top.Count];
        for (int i = 0; i < top.Count; i++)
            vertexNormals[i] = (edgeNormals[(i + top.Count - 1) % top.Count]
                + edgeNormals[i]).Normalized();

        var vertices = new List<Vector3>(top.Count * 2);
        var normals = new List<Vector3>(top.Count * 2);
        var indices = new List<int>(top.Count * 6);
        for (int i = 0; i < top.Count; i++)
        {
            int j = (i + 1) % top.Count;
            int b0 = vertices.Count;
            vertices.Add(top[i]);
            normals.Add(vertexNormals[i]);
            vertices.Add(top[j]);
            normals.Add(vertexNormals[j]);
            vertices.Add(bottom[j]);
            normals.Add(vertexNormals[j]);
            vertices.Add(bottom[i]);
            normals.Add(vertexNormals[i]);
            indices.AddRange(new[] { b0, b0 + 1, b0 + 2, b0, b0 + 2, b0 + 3 });
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = vertices.ToArray();
        arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
        arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();
        var arrayMesh = new ArrayMesh();
        arrayMesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        var instance = new MeshInstance3D
        {
            Name = "Skirt",
            Mesh = arrayMesh,
            // Dark earth; the game sun lifts it, so the albedo stays low like
            // the sunk aprons it hides.
            MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.10f, 0.08f, 0.055f),
                Roughness = 1.0f,
                CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            },
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = LandmarkFarRange,
            VisibilityRangeEndMargin = 200.0f,
        };
        root.AddChild(instance);
        landmark.GeometryInstances++;
        landmark.Triangles += top.Count * 2;
        landmark.Bytes += vertices.Count * 36L + indices.Count * 4L;
    }

    private void UpdateSilhouettes()
    {
        if (_silhouettes.Count == 0 || GetViewport().GetCamera3D() is not
            { Projection: Camera3D.ProjectionType.Perspective } camera)
        {
            return;
        }

        Vector2 viewport = GetViewport().GetVisibleRect().Size;
        float focalPixels = (camera.KeepAspect == Camera3D.KeepAspectEnum.Height
            ? viewport.Y : viewport.X) / (2 * Mathf.Tan(Mathf.DegToRad(camera.Fov * 0.5f)));
        if (focalPixels <= 0)
            return;

        Vector3 eye = camera.GlobalPosition;
        foreach (var (mesh, width, height, maxScale) in _silhouettes)
        {
            float distance = eye.DistanceTo(mesh.GlobalPosition);
            (float wide, float tall) = LandmarkSilhouette.ComputeScale(
                distance, focalPixels, width, height, maxScale);
            Vector3 scale = new(wide, tall, wide);
            if (!mesh.Scale.IsEqualApprox(scale))
                mesh.Scale = scale;
        }
    }

    private static void ConfigureModelLod(MeshInstance3D instance, float begin, float end)
    {
        instance.VisibilityRangeBegin = begin;
        instance.VisibilityRangeEnd = end;
        instance.VisibilityRangeBeginMargin = begin > 0 ? 50 : 0;
        instance.VisibilityRangeEndMargin = 50;
    }

    private static void EnsureLandmarkPackedMaterials()
    {
        if (s_landmarkPackedSingle is not null)
        {
            return;
        }

        s_landmarkPackedSingle = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed.gdshader"),
        };
        s_landmarkPackedDouble = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed_double.gdshader"),
        };
        s_landmarkPackedFarSingle = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed_far.gdshader"),
        };
        s_landmarkPackedFarDouble = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/landmark_packed_far_double.gdshader"),
        };
    }

    private static ShaderMaterial? ResolvePackedLandmarkMaterial(string? resourceName, bool farContrast) =>
        resourceName switch
        {
            LandmarkPackedSingleName => farContrast ? s_landmarkPackedFarSingle : s_landmarkPackedSingle,
            LandmarkPackedDoubleName => farContrast ? s_landmarkPackedFarDouble : s_landmarkPackedDouble,
            _ => null,
        };

    private void SpawnLandmarkPipelinePrewarm()
    {
        if (_landmarkPrewarmMesh is not null)
        {
            return;
        }

        var mesh = new ArrayMesh();
        var verts = new[]
        {
            new Vector3(0.0f, 0.0f, 0.0f),
            new Vector3(0.01f, 0.0f, 0.0f),
            new Vector3(0.0f, 0.01f, 0.0f),
        };
        var norms = new[] { Vector3.Up, Vector3.Up, Vector3.Up };
        var cols = new[] { Colors.White, Colors.White, Colors.White };
        var uvs = new[]
        {
            new Vector2(0.9f, 0.0f),
            new Vector2(0.9f, 0.0f),
            new Vector2(0.9f, 0.0f),
        };
        var uv2s = new[] { Vector2.Zero, Vector2.Zero, Vector2.Zero };
        var indices = new[] { 0, 1, 2 };

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = verts;
        arrays[(int)Mesh.ArrayType.Normal] = norms;
        arrays[(int)Mesh.ArrayType.Color] = cols;
        arrays[(int)Mesh.ArrayType.TexUV] = uvs;
        arrays[(int)Mesh.ArrayType.TexUV2] = uv2s;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var prewarmMats = new List<Material>(16)
        {
            s_landmarkPackedSingle!,
            s_landmarkPackedDouble!,
            s_landmarkPackedFarSingle!,
            s_landmarkPackedFarDouble!,
        };
        if (_networkMaterial is not null) prewarmMats.Add(_networkMaterial);
        if (_networkBridgeOpaqueMaterial is not null) prewarmMats.Add(_networkBridgeOpaqueMaterial);
        if (_networkRoadMaterial is not null) prewarmMats.Add(_networkRoadMaterial);
        if (_networkRoadOpaqueMaterial is not null) prewarmMats.Add(_networkRoadOpaqueMaterial);
        if (_defaultPalette is not null)
        {
            prewarmMats.Add(_defaultPalette.BakedMaterial);
            prewarmMats.Add(_defaultPalette.BakedMaterialOpaque);
            prewarmMats.Add(_defaultPalette.BlockMaterialOpaque);
            prewarmMats.Add(_defaultPalette.BakedDoubleSidedMaterial);
            if (_structureOpaqueShader is not null)
            {
                prewarmMats.Add(NewMaterial(_structureOpaqueShader, _defaultPalette, instanced: false));
            }
        }

        for (int i = 0; i < prewarmMats.Count; i++)
        {
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            mesh.SurfaceSetMaterial(i, prewarmMats[i]);
        }

        _landmarkPrewarmMesh = new MeshInstance3D
        {
            Name = "LandmarkPipelinePrewarm",
            Mesh = mesh,
            Position = new Vector3(0.0f, -5000.0f, 0.0f),
            ExtraCullMargin = 1_000_000.0f,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.On,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
        };
        if (_defaultPalette is not null && _kit.Length > 0)
        {
            AddInstancedPrewarmChild(_landmarkPrewarmMesh, _kit[0], _defaultPalette.InstancedMaterial, "InstancedPrewarm");
            AddInstancedPrewarmChild(_landmarkPrewarmMesh, _kit[0], _defaultPalette.InstancedMaterialOpaque, "InstancedOpaquePrewarm");
            if (_damagedKit.Length > 1)
            {
                AddInstancedPrewarmChild(_landmarkPrewarmMesh, _damagedKit[1], _defaultPalette.DamagedInstancedMaterial, "DamagedInstancedPrewarm");
            }
        }
        AddChild(_landmarkPrewarmMesh);
        _landmarkPrewarmFramesLeft = 2;
    }

    private static void AddInstancedPrewarmChild(
        Node3D parent, ArrayMesh unitMesh, ShaderMaterial material, string name)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = unitMesh,
            InstanceCount = 1,
        };
        var buffer = new float[FloatsPerInstance];
        buffer[0] = 0.01f;
        buffer[5] = 0.01f;
        buffer[10] = 0.01f;
        mm.Buffer = buffer;
        parent.AddChild(new MultiMeshInstance3D
        {
            Name = name,
            Multimesh = mm,
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            ExtraCullMargin = 1_000_000.0f,
        });
    }

    private static void ApplyLandmarkMaterials(MeshInstance3D instance, ArrayMesh mesh, bool farContrast)
    {
        EnsureLandmarkPackedMaterials();
        for (int i = 0; i < mesh.GetSurfaceCount(); i++)
        {
            Material? surfaceMat = mesh.SurfaceGetMaterial(i);
            if (ResolvePackedLandmarkMaterial(surfaceMat?.ResourceName, farContrast) is { } packed)
            {
                instance.SetSurfaceOverrideMaterial(i, packed);
                continue;
            }

            if (farContrast && surfaceMat is StandardMaterial3D source)
            {
                var adjusted = (StandardMaterial3D)source.Duplicate();
                adjusted.DiffuseMode = BaseMaterial3D.DiffuseModeEnum.LambertWrap;
                adjusted.Roughness = MathF.Max(source.Roughness, 0.90f);
                Color linear = source.AlbedoColor.SrgbToLinear();
                (float r, float g, float b) = LandmarkSilhouette.ComputeFarContrastLinear(
                    linear.R, linear.G, linear.B);
                adjusted.AlbedoColor = new Color(r, g, b, linear.A).LinearToSrgb();
                instance.SetSurfaceOverrideMaterial(i, adjusted);
            }
        }
    }

    private static void ApplyModelScorchMaterials(MeshInstance3D instance, ArrayMesh mesh, float scorch)
    {
        float s = Math.Clamp(scorch, 0.0f, 1.0f);
        bool hasPackedSurface = false;
        for (int i = 0; i < mesh.GetSurfaceCount(); i++)
        {
            Material? surfaceMat = mesh.SurfaceGetMaterial(i);
            if (surfaceMat is not null
                && (surfaceMat.ResourceName == LandmarkPackedSingleName
                    || surfaceMat.ResourceName == LandmarkPackedDoubleName))
            {
                hasPackedSurface = true;
                continue;
            }

            Material? baseMat = instance.GetSurfaceOverrideMaterial(i) ?? surfaceMat;
            if (baseMat is not StandardMaterial3D source)
            {
                continue;
            }

            var scorched = (StandardMaterial3D)source.Duplicate();
            Color col = source.AlbedoColor;
            float luma = col.R * 0.299f + col.G * 0.587f + col.B * 0.114f;
            var sootTarget = new Color(luma * 0.34f + 0.04f, luma * 0.32f + 0.036f, luma * 0.30f + 0.034f, col.A);
            scorched.AlbedoColor = col.Lerp(sootTarget, Math.Clamp(s * 0.85f, 0.25f, 0.88f));
            scorched.Roughness = MathF.Max(source.Roughness, 0.95f);
            scorched.MetallicSpecular = MathF.Min(source.MetallicSpecular, 0.05f);
            instance.SetSurfaceOverrideMaterial(i, scorched);
        }

        if (hasPackedSurface)
        {
            instance.SetInstanceShaderParameter(ParamScorchFactor, s);
        }
    }

    private void RecordLandmarkBuild(Landmark landmark)
    {
        landmark.Built = true;
        _landmarkBytes += landmark.Bytes;
        ResidentGeometryInstances += landmark.GeometryInstances;
        ResidentTrianglesBaked += landmark.Triangles;
    }

    /// <summary>Vertical extent of a built mesh (node-local metres).</summary>
    private static (float Bottom, float Top) Bounds(NetMesh mesh)
    {
        if (mesh.Count == 0)
        {
            return (0.0f, 0.0f);
        }

        float bottom = float.MaxValue, top = float.MinValue;
        foreach (Vector3 vertex in mesh.Vertices)
        {
            bottom = Math.Min(bottom, vertex.Y);
            top = Math.Max(top, vertex.Y);
        }

        return (bottom, top);
    }

    private static string Describe(Dictionary<string, int> parts)
    {
        var builder = new System.Text.StringBuilder();
        foreach (KeyValuePair<string, int> part in parts)
        {
            if (builder.Length > 0)
            {
                builder.Append(", ");
            }

            builder.Append(part.Key).Append(' ').Append(part.Value);
        }

        return builder.Length == 0 ? "none" : builder.ToString();
    }

    private MeshInstance3D? MakeLandmarkMesh(Node3D node, string name, NetMesh mesh,
        Material material, Vector4 fade, float rangeBegin, float rangeEnd, bool shadows)
    {
        if (mesh.Count == 0)
        {
            return null;
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = mesh.Vertices.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV] = mesh.Uv.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV2] = mesh.Uv2.ToArray();
        arrays[(int)Mesh.ArrayType.Color] = mesh.Colors.ToArray();
        var arrayMesh = new ArrayMesh();
        arrayMesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        var instance = new MeshInstance3D
        {
            Name = name,
            Mesh = arrayMesh,
            MaterialOverride = material,
            CastShadow = shadows
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeBegin = rangeBegin,
            VisibilityRangeEnd = rangeEnd,
            VisibilityRangeEndMargin = 200.0f,
        };
        instance.SetInstanceShaderParameter("fade", fade);
        node.AddChild(instance);
        return instance;
    }

    private void UpdateLandmarkShadows()
    {
        foreach (Landmark landmark in _landmarks)
        {
            if (landmark.Near is null)
            {
                continue;
            }

            GeometryInstance3D.ShadowCastingSetting setting =
                DistanceToFocus(landmark.Centre) <= LandmarkShadowRadius
                    ? GeometryInstance3D.ShadowCastingSetting.On
                    : GeometryInstance3D.ShadowCastingSetting.Off;
            if (landmark.Near.CastShadow != setting)
            {
                landmark.Near.CastShadow = setting;
            }

            if (landmark.NearDeck is not null && landmark.NearDeck.CastShadow != setting)
            {
                landmark.NearDeck.CastShadow = setting;
            }
            if (landmark.Mid is not null && landmark.Mid.CastShadow != setting)
            {
                landmark.Mid.CastShadow = setting;
            }
        }
    }

    private static int ClosestWall(float[][] walls, float r, float g, float b)
    {
        int best = 0;
        float bestDistance = float.MaxValue;
        for (int i = 0; i < walls.Length && i < 16; i++)
        {
            float[] c = walls[i];
            if (c.Length < 3)
            {
                continue;
            }

            float d = (c[0] - r) * (c[0] - r) + (c[1] - g) * (c[1] - g) + (c[2] - b) * (c[2] - b);
            if (d < bestDistance)
            {
                bestDistance = d;
                best = i;
            }
        }

        return best;
    }

    private Color LandmarkColour(Landmark landmark)
    {
        // Dams are concrete: the palette wall closest to weathered concrete
        // (.70/.69/.66), with no facade windows (style 0). Looked up by colour, not
        // index, so palettes without a concrete row still get a light grey wall.
        // The seed keeps the per-landmark weathering the shader applies to walls
        // (spec 0009 14).
        if (landmark.Kind == "dam")
        {
            int wall = ClosestWall(landmark.Palette.Data.Walls, 0.70f, 0.69f, 0.66f);
            ulong mixed = (landmark.Key ^ (landmark.Key >> 29)) * 0xBF58476D1CE4E5B9UL;
            float seed = ((mixed >> 40) & 255) / 255.0f;
            return new Color(wall / 15.0f, 0.0f, 0.0f, seed);
        }

        // Reuse the baked-mesh palette lookup: limestone walls and slate roofs for
        // the stone kinds. Abbeys/cathedrals take the church facade style (tall
        // lancet-like openings) rather than the generic abbey style, whose 3 m
        // window grid reads as an office block on a 55 m tower. Works and the
        // bascule use the industrial palette; the lighthouse its own white row.
        string archetype = landmark.Kind switch
        {
            // Named abbeys, cathedrals and churches are stone: use the
            // palette's `cathedral` row (Caen limestone in Normandy, pale
            // limestone in the north, Portland stone in England, Haussmann
            // limestone in Paris) rather than the `church` row, whose northern
            // variants alternate red brick and limestone and made Amiens,
            // Beauvais and Saint-Omer read as brick parish churches. Both rows
            // use facade style 3, so the window treatment is the same.
            "abbey" or "cathedral" or "church" => "cathedral",
            "works" or "bridge_bascule" or "tower" or "pen" => "industrial",
            _ => landmark.Kind,
        };
        int index = Array.IndexOf(StructureCell.Archetypes, archetype);
        if (index < 0)
        {
            index = Array.IndexOf(StructureCell.Archetypes, "church");
        }

        if (index < 0)
        {
            index = 0;
        }

        Color colour = PaletteColour(landmark.Palette, (byte)index,
            (byte)(landmark.Key & 7), landmark.Key);
        if (landmark.Kind == "pen")
        {
            // A concrete shelter has no window grid: the only openings are the
            // bay quads the recipe draws, so force facade style 0 (none). The
            // wall and roof indices stay the industrial row's grey concrete.
            colour = new Color(colour.R, colour.G, 0.0f, colour.A);
        }

        return colour;
    }

    private double DistanceToFocus(Vector2 point)
    {
        double dx = point.X - _focusEast, dy = point.Y - _focusNorth;
        return Math.Sqrt(dx * dx + dy * dy);
    }

    private void UpdateShadows()
    {
        foreach (Resident resident in _resident.Values)
        {
            if (resident.Kind != Kind.Cell)
            {
                continue;
            }

            (int x, int y) = ((int)Math.Floor(resident.Centre.X / _cellSize),
                (int)Math.Floor(resident.Centre.Y / _cellSize));
            bool shadows = _qualityAllowShadows && RectDistance(x, y, _cellSize) <= ShadowRadius;
            if (shadows == resident.Shadows)
            {
                continue;
            }

            resident.Shadows = shadows;
            foreach (Node child in resident.Node.GetChildren())
            {
                if (child is not GeometryInstance3D geometry)
                {
                    continue;
                }

                // Roads, railways and bridges never cast shadows. A large
                // category may now span several surfaces ("Network_1", …).
                string name = child.Name.ToString();
                if (!name.StartsWith("Network", StringComparison.Ordinal)
                    && !name.StartsWith("Bridges", StringComparison.Ordinal))
                {
                    geometry.CastShadow = shadows
                        ? GeometryInstance3D.ShadowCastingSetting.On
                        : GeometryInstance3D.ShadowCastingSetting.Off;
                }
            }
        }
    }

    private void WorkerLoop()
    {
        try
        {
            foreach (Request request in _requests.GetConsumingEnumerable())
            {
                if (request.WarmLandmark is { } warmLandmark)
                {
                    WarmLandmarkTerrain(warmLandmark);
                    continue;
                }

                _results.Enqueue(Decode(request));
            }
        }
        catch (InvalidOperationException)
        {
            // Collection completed during shutdown.
        }
    }

    private Decoded Decode(Request request)
    {
        long started = MeasureCells ? Stopwatch.GetTimestamp() : 0;
        List<Vector3>? vertices = null;
        List<Vector2>? uv = null;
        List<Vector2>? uv2 = null;
        List<Color>? colors = null;
        NetMesh? roads = null;
        NetMesh? bridges = null;
        bool[]? recordInWater = null;
        bool[]? meshInWater = null;
        try
        {
            (byte[] compressed, int compressedLength, bool pooledCompressed) = ReadFileBytesPooled(request.Path);
            StructureCell.Data data;
            try
            {
                data = StructureCell.Decode(compressed, compressedLength);
            }
            finally
            {
                if (pooledCompressed)
                {
                    ArrayPool<byte>.Shared.Return(compressed);
                }
            }
            // Group records by roof so each roof type fills one contiguous buffer.
            Array.Sort(data.Records, (a, b) => a.Roof.CompareTo(b.Roof));
            var start = new int[StructureCell.RoofCount];
            var count = new int[StructureCell.RoofCount];
            for (int i = 0; i < data.Records.Length; i++)
            {
                int roof = (int)data.Records[i].Roof;
                if (count[roof]++ == 0)
                {
                    start[roof] = i;
                }
            }

            // Instance buffers are allocated here on the worker thread; the main
            // thread only fills them (spec 0009 step 16c).
            var buffers = new float[StructureCell.RoofCount][];
            for (int roof = 0; roof < StructureCell.RoofCount; roof++)
            {
                buffers[roof] = new float[count[roof] * FloatsPerInstance];
            }

            // Upper bound for the baked-vertex lists (walls 6 per ring edge plus
            // the roof triangulation); pre-sizing avoids list regrowth on the
            // main thread. Block prisms emit directly into quadrant NetMeshes.
            if (request.Kind == Kind.Cell)
            {
                int baked = 0;
                foreach (StructureCell.Mesh mesh in data.Meshes)
                {
                    foreach (int ring in mesh.RingSizes)
                    {
                        baked += ring * 6;
                    }

                    baked += mesh.Triangles.Length;
                }

                vertices = RentVec3(baked);
                uv = RentVec2(baked);
                uv2 = RentVec2(baked);
                colors = RentColor(baked);
            }
            else
            {
                vertices = EmptyVec3;
                uv = EmptyVec2;
                uv2 = EmptyVec2;
                colors = EmptyColor;
            }

            double size = request.Kind == Kind.Cell ? _cellSize : _blockSize;
            double originEast = request.X * size;
            double originNorth = request.Y * size;
            if (_waterways is { } waterways)
            {
                Vector2I tileKey = WaterwayData.Key(originEast, originNorth);
                WaterwayData.Tile? waterTile = waterways.Get(tileKey);
                double tileOriginE = tileKey.X * (double)WaterwayData.TileSize;
                double tileOriginN = tileKey.Y * (double)WaterwayData.TileSize;

                bool PointInWater(double worldE, double worldN)
                {
                    if (Airfield.IsInClearZone(worldE, worldN, 40.0))
                    {
                        return false;
                    }
                    double lx = worldE - tileOriginE;
                    double ly = worldN - tileOriginN;
                    if (lx >= 0.0 && lx < WaterwayData.TileSize
                        && ly >= 0.0 && ly < WaterwayData.TileSize)
                    {
                        return waterTile is not null && waterTile.ContainsPoint(lx, ly);
                    }
                    return waterways.IsWater(worldE, worldN);
                }

                for (int i = 0; i < data.Records.Length; i++)
                {
                    ref readonly StructureCell.Record rec = ref data.Records[i];
                    if (PointInWater(originEast + rec.East, originNorth + rec.North))
                    {
                        if (recordInWater is null)
                        {
                            recordInWater = ArrayPool<bool>.Shared.Rent(data.Records.Length);
                            Array.Clear(recordInWater, 0, data.Records.Length);
                        }
                        recordInWater[i] = true;
                    }
                }

                for (int i = 0; i < data.Meshes.Length; i++)
                {
                    StructureCell.Mesh mesh = data.Meshes[i];
                    int points = mesh.Points.Length / 2;
                    int outer = mesh.RingSizes.Length > 0 ? Math.Min(mesh.RingSizes[0], points) : points;
                    if (outer >= 3)
                    {
                        double sumE = 0.0, sumN = 0.0;
                        for (int p = 0; p < outer; p++)
                        {
                            sumE += mesh.Points[p * 2];
                            sumN += mesh.Points[p * 2 + 1];
                        }
                        if (PointInWater(originEast + sumE / outer, originNorth + sumN / outer))
                        {
                            if (meshInWater is null)
                            {
                                meshInWater = ArrayPool<bool>.Shared.Rent(data.Meshes.Length);
                                Array.Clear(meshInWater, 0, data.Meshes.Length);
                            }
                            meshInWater[i] = true;
                        }
                    }
                }
            }

            var polish = new NetworkPolishPlan();
            t_polishWorkspace ??= new NetworkPolishWorkspace();
            NetworkPolishPlanner.Plan(data, originEast, originNorth, polish, t_polishWorkspace);
            (int roadVerts, int bridgeVerts) = NetworkCapacity(data, polish);
            RoadsideBlockData? roadsideBlock = request.Kind == Kind.Block
                ? RoadsideAvenuePlanner.PlanBlock(
                    request.X, request.Y, _blockSize, data,
                    Precincts, static (e, n) => Airfield.IsInClearZone(e, n, 40.0))
                : null;
            RoadsideExclusionIndex? roadsideCell = request.Kind == Kind.Cell
                ? RoadsideAvenuePlanner.BuildCellExclusion(request.X, request.Y, _cellSize, data)
                : null;
            roads = RentNetMesh(roadVerts);
            bridges = RentNetMesh(bridgeVerts);
            return new Decoded
            {
                Request = request,
                Data = data,
                RoofStart = start,
                RoofCount = count,
                Buffers = buffers,
                Vertices = vertices,
                Uv = uv,
                Uv2 = uv2,
                Colors = colors,
                Roads = roads,
                Bridges = bridges,
                RecordInWater = recordInWater,
                MeshInWater = meshInWater,
                RoadsideBlock = roadsideBlock,
                RoadsideCell = roadsideCell,
                Polish = polish,
                LoadMilliseconds = started == 0 ? 0 : Elapsed(started),
            };
        }
        catch (Exception error)
        {
            if (vertices is not null) ReturnVec3(vertices);
            if (uv is not null) ReturnVec2(uv);
            if (uv2 is not null) ReturnVec2(uv2);
            if (colors is not null) ReturnColor(colors);
            if (roads is not null) ReturnNetMesh(roads);
            if (bridges is not null) ReturnNetMesh(bridges);
            if (recordInWater is not null) ArrayPool<bool>.Shared.Return(recordInWater);
            if (meshInWater is not null) ArrayPool<bool>.Shared.Return(meshInWater);
            return new Decoded { Request = request, Error = error.Message };
        }
    }

    /// <summary>
    /// Upper-bound vertex counts for the road and bridge accumulators, from the
    /// same densify step and segment cap as <see cref="StructureNetwork"/>. Sizing
    /// the lists here (worker thread) keeps large network meshes from regrowing
    /// and copying on the main thread.
    /// </summary>
    [ThreadStatic]
    private static NetworkPolishWorkspace? t_polishWorkspace;

    private static (int Roads, int Bridges) NetworkCapacity(
        StructureCell.Data data, NetworkPolishPlan polish)
    {
        int roads = 0, bridges = 0;
        foreach (StructureCell.Line line in data.Lines)
        {
            if (line.Points.Length < 4)
            {
                continue;
            }

            bool bridge = (line.Flags & StructureCell.LineBridge) != 0
                && line.Bridge != StructureCell.Bridge.None;
            int samples = NetworkSamples(
                line, bridge ? StructureNetwork.DeckStep : StructureNetwork.DrapeStep);
            if (samples < 2)
            {
                continue;
            }

            if (bridge)
            {
                // Deck, walkway, sides and parapets are ~102 vertices per segment;
                // piers, arches and trusses add a bounded extra per bridge.
                bridges += (samples - 1) * 120 + 4_000;
            }
            else
            {
                roads += (samples - 1) * 6;
            }
        }

        roads += polish.JunctionCaps.Count * StructureNetwork.JunctionCapVertices
            + polish.LevelCrossings.Count * StructureNetwork.LevelCrossingVertices;
        for (int i = 0; i < polish.Embankments.Count; i++)
        {
            roads += (polish.Embankments[i].NodeCount - 1)
                * StructureNetwork.EmbankmentVerticesPerSegment;
        }

        return (roads, bridges);
    }

    private static int NetworkSamples(StructureCell.Line line, double step)
    {
        int samples = 0;
        int points = line.Points.Length / 2;
        for (int i = 0; i < points - 1; i++)
        {
            double e0 = line.Points[i * 2], n0 = line.Points[i * 2 + 1];
            double e1 = line.Points[i * 2 + 2], n1 = line.Points[i * 2 + 3];
            double length = Math.Sqrt((e1 - e0) * (e1 - e0) + (n1 - n0) * (n1 - n0));
            if (length < 0.05)
            {
                continue;
            }

            int steps = Math.Clamp((int)Math.Ceiling(length / step), 1, 200);
            samples += samples == 0 ? steps + 1 : steps;
        }

        return samples;
    }

    private static (byte[] Buffer, int Length, bool Pooled) ReadFileBytesPooled(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && File.Exists(global))
        {
            using var fs = new FileStream(
                global,
                FileMode.Open,
                System.IO.FileAccess.Read,
                FileShare.Read,
                bufferSize: 16384);
            int length = checked((int)fs.Length);
            if (length == 0)
            {
                return (Array.Empty<byte>(), 0, false);
            }

            byte[] buffer = ArrayPool<byte>.Shared.Rent(length);
            try
            {
                fs.ReadExactly(buffer.AsSpan(0, length));
                return (buffer, length, true);
            }
            catch
            {
                ArrayPool<byte>.Shared.Return(buffer);
                throw;
            }
        }

        byte[] bytes = FileAccess.GetFileAsBytes(path);
        return (bytes, bytes.Length, false);
    }

    // ---------------------------------------------------------------- finishing

    private Job? StartJob(Decoded decoded, long key)
    {
        if (decoded.Data is null)
        {
            GD.PushError($"Structures: {decoded.Request.Path}: {decoded.Error}");
            return null;
        }

        bool isCell = decoded.Request.Kind == Kind.Cell;
        bool trackDestruction = _destructionState is not null && isCell;
        bool trackBlock = !isCell;
        uint initRev = 0;
        RazedSectorMask initRazed = default;
        bool initHasDamage = false;
        if (trackDestruction)
        {
            initRev = _destructionState!.GetCellRevision(decoded.Request.X, decoded.Request.Y);
            initRazed = _destructionState.GetRazedMask(decoded.Request.X, decoded.Request.Y);
            initHasDamage = initRev > 0 || !initRazed.IsEmpty;
        }

        // All buffers and vertex lists were allocated on the worker thread in
        // Decode; this only wires them to the job (spec 0009 step 16c).
        return new Job
        {
            Decoded = decoded,
            Key = key,
            Buffers = decoded.Buffers,
            Filled = new int[StructureCell.RoofCount],
            Vertices = decoded.Vertices,
            Uv = decoded.Uv,
            Uv2 = decoded.Uv2,
            Colors = decoded.Colors,
            Roads = decoded.Roads,
            Bridges = decoded.Bridges,
            InitialRevision = initRev,
            InitialRazedMask = initRazed,
            InitialHasDamage = initHasDamage,
            RawRecords = trackDestruction ? new ResidentRecordRef[decoded.Data.Records.Length] : null,
            ExtrudedSlices = trackDestruction && decoded.Data.Meshes.Length > 0
                ? new List<ResidentExtrudedSlice>(decoded.Data.Meshes.Length)
                : null,
            RoofInstances = (trackDestruction || trackBlock)
                ? new MultiMeshInstance3D?[StructureCell.RoofCount]
                : null,
            ExtrudedInstances = trackDestruction && decoded.Data.Meshes.Length > 0
                ? new List<MeshInstance3D>()
                : null,
            InitialOverlays = initHasDamage ? new List<InitialOverlayItem>[4] : null,
            InitialStates = initHasDamage
                ? new List<(bool, int, DamageStage, byte, DamagedMeshKind, int)>()
                : null,
            InitialOverlayLayers = initHasDamage ? new DamageOverlayLayer?[4] : null,
            BlockTowers = trackBlock ? new List<BlockTowerRef>() : null,
            BlockMeshInstances = trackBlock ? new List<MeshInstance3D>(4) : null,
        };
    }

    /// <summary>Advances a job within the budget; returns true once committed.</summary>
    private bool StepJob(Job job, double budgetMilliseconds)
    {
        if (!MeasureCells || job.Decoded.Request.Kind != Kind.Cell)
            return AdvanceJob(job, budgetMilliseconds);
        long started = Stopwatch.GetTimestamp();
        bool finished = AdvanceJob(job, budgetMilliseconds);
        job.MainMilliseconds += Elapsed(started);
        if (finished)
        {
            CellLoadSamples.Add(job.Decoded.LoadMilliseconds);
            CellCommitSamples.Add(job.MainMilliseconds);
        }
        return finished;
    }

    private bool AdvanceJob(Job job, double budgetMilliseconds)
    {
        long start = Stopwatch.GetTimestamp();
        StructureCell.Data data = job.Decoded.Data!;
        Request request = job.Decoded.Request;
        double size = request.Kind == Kind.Cell ? _cellSize : _blockSize;
        double originEast = request.X * size;
        double originNorth = request.Y * size;
        double centreEast = originEast + size * 0.5;
        double centreNorth = originNorth + size * 0.5;

        while (job.RecordIndex < data.Records.Length)
        {
            bool inWater = job.Decoded.RecordInWater is { } rw && rw[job.RecordIndex];
            AddInstance(job, data.Records[job.RecordIndex], originEast, originNorth,
                centreEast, centreNorth, inWater);
            job.RecordIndex++;
            // Check after every 8 records: a single record is cheap, but a cold
            // first batch must not overrun the budget by a 32-record chunk.
            if ((job.RecordIndex & 3) == 0 && Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        while (job.MeshIndex < data.Meshes.Length)
        {
            bool meshInWater = job.Decoded.MeshInWater is { } mw && mw[job.MeshIndex];
            AddBakedMesh(job, data.Meshes[job.MeshIndex], request.Kind, originEast,
                originNorth, centreEast, centreNorth, meshInWater);
            job.MeshIndex++;
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        var frame = new StructureNetwork.Frame(originEast, originNorth, centreEast, centreNorth);
        while (job.LineIndex < data.Lines.Length)
        {
            StructureCell.Line line = data.Lines[job.LineIndex];
            if (!LineInClearZone(line, originEast, originNorth))
            {
                StructureNetwork.AddLine(
                    job.Roads, job.Bridges, line, frame, _map, isBlock: request.Kind == Kind.Block);
            }

            job.LineIndex++;
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        if (job.Decoded.Polish is { } polish)
        {
            while (job.PolishCapIndex < polish.JunctionCaps.Count)
            {
                JunctionCapPlan cap = polish.JunctionCaps[job.PolishCapIndex];
                if (!Airfield.IsInClearZone(cap.East, cap.North))
                {
                    StructureNetwork.AddJunctionCap(job.Roads, cap, frame, _map);
                }

                job.PolishCapIndex++;
                if ((job.PolishCapIndex & 3) == 0 && Elapsed(start) >= budgetMilliseconds)
                {
                    return false;
                }
            }

            while (job.PolishCrossingIndex < polish.LevelCrossings.Count)
            {
                LevelCrossingPlan crossing = polish.LevelCrossings[job.PolishCrossingIndex];
                if (!Airfield.IsInClearZone(crossing.CenterEast, crossing.CenterNorth))
                {
                    StructureNetwork.AddLevelCrossing(job.Roads, crossing, frame, _map);
                }

                job.PolishCrossingIndex++;
                if (Elapsed(start) >= budgetMilliseconds)
                {
                    return false;
                }
            }

            while (job.PolishEmbankmentIndex < polish.Embankments.Count)
            {
                RailEmbankmentRun run = polish.Embankments[job.PolishEmbankmentIndex];
                if (!EmbankmentInClearZone(run, polish.EmbankmentNodes))
                {
                    StructureNetwork.AddRailEmbankment(
                        job.Roads, run, polish.EmbankmentNodes, frame, _map);
                }

                job.PolishEmbankmentIndex++;
                if (Elapsed(start) >= budgetMilliseconds)
                {
                    return false;
                }
            }
        }

        if (request.Kind == Kind.Block && !StepPartitionNetworkQuadrants(
                ref job.Roads, ref job.RoadQuadrants, ref job.RoadQuadMinX, ref job.RoadQuadMaxX,
                ref job.RoadQuadMinZ, ref job.RoadQuadMaxZ, ref job.RoadQuadVertexCursor,
                start, budgetMilliseconds))
        {
            return false;
        }

        if (request.Kind == Kind.Block && !StepPartitionNetworkQuadrants(
                ref job.Bridges, ref job.BridgeQuadrants, ref job.BridgeQuadMinX, ref job.BridgeQuadMaxX,
                ref job.BridgeQuadMinZ, ref job.BridgeQuadMaxZ, ref job.BridgeQuadVertexCursor,
                start, budgetMilliseconds))
        {
            return false;
        }

        if (job.CommitSteps is null)
        {
            if (Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }

            PrepareCommit(job, centreEast, centreNorth);
        }

        while (job.CommitIndex < job.CommitSteps!.Count)
        {
            job.CommitSteps[job.CommitIndex++]();
            if (job.CommitIndex < job.CommitSteps.Count && Elapsed(start) >= budgetMilliseconds)
            {
                return false;
            }
        }

        FinishCommit(job, centreEast, centreNorth);
        return true;
    }

    private static bool LineInClearZone(StructureCell.Line line, double originEast,
        double originNorth)
    {
        for (int i = 0; i < line.Points.Length; i += 2)
        {
            if (Airfield.IsInClearZone(originEast + line.Points[i],
                    originNorth + line.Points[i + 1]))
            {
                return true;
            }
        }

        return false;
    }

    private static bool EmbankmentInClearZone(
        in RailEmbankmentRun run, List<RailEmbankmentNode> nodes)
    {
        for (int i = 0; i < run.NodeCount; i++)
        {
            RailEmbankmentNode n = nodes[run.StartNode + i];
            if (Airfield.IsInClearZone(n.East, n.North))
            {
                return true;
            }
        }

        return false;
    }

    private void AddInstance(Job job, StructureCell.Record record, double originEast,
        double originNorth, double centreEast, double centreNorth, bool inWater = false)
    {
        int roof = (int)record.Roof;
        int slot = job.Filled[roof];
        float[] buffer = job.Buffers[roof];
        double east = originEast + record.East;
        double north = originNorth + record.North;

        int recIndex = -1;
        ulong canonicalId = 0;
        if (job.RawRecords is not null)
        {
            canonicalId = StructureIdentity.CanonicalId(in record);
            byte subSector = (byte)WorldDestructionState.ComputeSubSector(record.East, record.North);
            byte recFlags = StructureIdentity.IsChurchTower(canonicalId)
                ? ResidentRecordRef.FlagChurchTower
                : (byte)0;
            bool skipped = Airfield.IsInClearZone(east, north, AirfieldMargin)
                || Precincts.Contains(east, north) || inWater;
            if (skipped)
            {
                recFlags |= ResidentRecordRef.FlagSkipped;
            }
            recIndex = job.RawRecordWrite++;
            job.RawRecords[recIndex] = new ResidentRecordRef(
                canonicalId, slot, (byte)roof, subSector, record.Archetype, recFlags);
            if (skipped)
            {
                Array.Clear(buffer, slot * FloatsPerInstance, FloatsPerInstance);
                job.Filled[roof] = slot + 1;
                return;
            }
        }
        else if (Airfield.IsInClearZone(east, north, AirfieldMargin)
            || Precincts.Contains(east, north) || inWater)
        {
            // Zero-scale instance: keeps buffer layout simple, draws nothing.
            Array.Clear(buffer, slot * FloatsPerInstance, FloatsPerInstance);
            job.Filled[roof] = slot + 1;
            return;
        }
        else if (job.BlockTowers is not null)
        {
            canonicalId = StructureIdentity.CanonicalId(in record);
            if (StructureIdentity.IsChurchTower(canonicalId))
            {
                job.BlockTowers.Add(new BlockTowerRef
                {
                    CanonicalId = canonicalId,
                    Roof = (byte)roof,
                    Slot = slot,
                    EastInBlockM = record.East,
                    NorthInBlockM = record.North,
                });
            }
        }

        float c = MathF.Cos(record.Yaw), s = MathF.Sin(record.Yaw);
        double hl = record.Length * 0.5, hw = record.Width * 0.5;
        double minGround = double.MaxValue, maxGround = double.MinValue;
        for (int k = 0; k < 4; k++)
        {
            double dl = (k & 1) == 0 ? -hl : hl;
            double dw = (k & 2) == 0 ? -hw : hw;
            double h = _map.HeightAt(east + dl * c - dw * s, north + dl * s + dw * c);
            minGround = Math.Min(minGround, h);
            maxGround = Math.Max(maxGround, h);
        }

        double baseY = minGround - 0.4;
        float height = (float)(maxGround + record.Eave - baseY);
        // Godot: X = east, Z = −north. Rotation about +Y by yaw maps the local
        // long axis (+X) to (cos, 0, −sin), i.e. east·cos + north·sin.
        var xAxis = new Vector3(c, 0.0f, -s) * record.Length;
        var yAxis = new Vector3(0.0f, height, 0.0f);
        var zAxis = new Vector3(s, 0.0f, c) * record.Width;
        var origin = new Vector3((float)(east - centreEast), (float)baseY,
            (float)-(north - centreNorth));
        Color colour = PaletteColour(PaletteOf(job.Decoded.Request), record.Archetype,
            record.Variant, record.Id);
        int o = slot * FloatsPerInstance;

        float scorchF = 0.0f;
        if (job.InitialHasDamage && recIndex >= 0)
        {
            BuildingDamageFlags initFlags = _destructionState!.GetBuildingFlags(
                job.Decoded.Request.X, job.Decoded.Request.Y,
                canonicalId, record.East, record.North);
            if (initFlags.Stage >= DamageStage.Gutted)
            {
                Array.Clear(buffer, o, FloatsPerInstance);
                job.Filled[roof] = slot + 1;

                DamagedMeshKind kind = StructureDestructionMapping.SelectDamagedMeshKind(
                    initFlags.Stage, canonicalId);
                scorchF = StructureDestructionMapping.ScorchFactor(initFlags);
                Transform3D overlayTransform = BuildDamagedTransform(
                    xAxis, yAxis, zAxis, origin, kind, initFlags.BreachVariant,
                    record.Archetype, _destructionState);
                var list = job.InitialOverlays![(int)kind] ??= new List<InitialOverlayItem>();
                int overlaySlot = list.Count;
                list.Add(new InitialOverlayItem(kind, overlayTransform, colour, scorchF, false, recIndex));
                job.InitialStates!.Add((false, recIndex, initFlags.Stage,
                    StructureDestructionMapping.QuantizeScorch(scorchF), kind, overlaySlot));
                return;
            }

            if (initFlags.Stage == DamageStage.Light)
            {
                scorchF = StructureDestructionMapping.ScorchFactor(initFlags);
                job.InitialStates!.Add((false, recIndex, DamageStage.Light,
                    StructureDestructionMapping.QuantizeScorch(scorchF), DamagedMeshKind.None, -1));
            }
        }

        // MultiMesh Transform3D buffer layout: 3×4 row-major (basis rows + origin).
        buffer[o + 0] = xAxis.X; buffer[o + 1] = yAxis.X; buffer[o + 2] = zAxis.X; buffer[o + 3] = origin.X;
        buffer[o + 4] = xAxis.Y; buffer[o + 5] = yAxis.Y; buffer[o + 6] = zAxis.Y; buffer[o + 7] = origin.Y;
        buffer[o + 8] = xAxis.Z; buffer[o + 9] = yAxis.Z; buffer[o + 10] = zAxis.Z; buffer[o + 11] = origin.Z;
        buffer[o + 12] = colour.R; buffer[o + 13] = colour.G; buffer[o + 14] = colour.B; buffer[o + 15] = colour.A;
        buffer[o + 16] = StructureKit.RoofHeight(record.Roof, record.Length, record.Width, record.Pitch);
        buffer[o + 17] = scorchF; buffer[o + 18] = 0.0f; buffer[o + 19] = 0.0f;
        job.Filled[roof] = slot + 1;
    }

    private void AddBakedMesh(Job job, StructureCell.Mesh mesh, Kind kind, double originEast,
        double originNorth, double centreEast, double centreNorth, bool inWater = false)
    {
        if (inWater)
        {
            return;
        }
        int points = mesh.Points.Length / 2;
        if (points < 3 || mesh.Triangles.Length < 3)
        {
            return;
        }

        double sumE = 0.0, sumN = 0.0;
        for (int i = 0; i < points; i++)
        {
            sumE += mesh.Points[i * 2];
            sumN += mesh.Points[i * 2 + 1];
        }

        if (Airfield.IsInClearZone(originEast + sumE / points, originNorth + sumN / points,
                AirfieldMargin))
        {
            return;
        }

        // Ground: min/max over the outer ring (≤ 24 samples on big L2 prisms).
        int outer = mesh.RingSizes.Length > 0 ? mesh.RingSizes[0] : points;
        if (outer >= 3 && Precincts.ContainsFootprintCentre(mesh.Points, outer, originEast, originNorth))
        {
            return;
        }

        int step = Math.Max(1, outer / 24);
        double minGround = double.MaxValue, maxGround = double.MinValue;
        for (int i = 0; i < outer; i += step)
        {
            double h = _map.HeightAt(originEast + mesh.Points[i * 2],
                originNorth + mesh.Points[i * 2 + 1]);
            minGround = Math.Min(minGround, h);
            maxGround = Math.Max(maxGround, h);
        }

        float baseY = (float)(minGround - (kind == Kind.Block ? 2.0 : 0.4));
        float bodyTop = (float)(maxGround - baseY + mesh.Eave);
        float topY = baseY + bodyTop;
        PaletteSet palette = PaletteOf(job.Decoded.Request);
        // Merged L2 prisms carry their dominant member's archetype and variant (spec 0009
        // / build_structures.py dominant_palette_key), so they use the same wall/roof
        // palette lookup as instanced and extruded buildings rather than one flat block row.
        Color colour = PaletteColour(palette, mesh.Archetype, mesh.Variant, mesh.Id);
        if (kind == Kind.Cell)
        {
            // Extruded footprints carry a flat top until hipped skeleton roofs
            // exist; tile colours read wrong flat, so use slate, dark slate or zinc.
            colour.G = FlatRoofColours[mesh.Variant % FlatRoofColours.Length] / 15.0f;
        }

        float scorchF = 0.0f;
        ulong canonicalId = 0;
        byte subSector = 0;
        float obbCe = 0.0f, obbCn = 0.0f, obbLen = 0.0f, obbWid = 0.0f, obbYaw = 0.0f;
        bool trackExtruded = kind == Kind.Cell && job.ExtrudedSlices is not null;
        if (trackExtruded)
        {
            canonicalId = StructureIdentity.CanonicalId(mesh);
            double localCentroidE = sumE / points;
            double localCentroidN = sumN / points;
            subSector = (byte)WorldDestructionState.ComputeSubSector(localCentroidE, localCentroidN);
            StructureDestructionMapping.ComputeOrientedBox2D(
                mesh.Points, outer, originEast, originNorth, centreEast, centreNorth,
                out obbCe, out obbCn, out obbLen, out obbWid, out obbYaw);

            if (job.InitialHasDamage)
            {
                BuildingDamageFlags initFlags = _destructionState!.GetBuildingFlags(
                    job.Decoded.Request.X, job.Decoded.Request.Y,
                    canonicalId, localCentroidE, localCentroidN);
                scorchF = StructureDestructionMapping.ScorchFactor(initFlags);
                if (initFlags.Stage >= DamageStage.Gutted)
                {
                    int extIdx = job.ExtrudedSlices!.Count;
                    job.ExtrudedSlices.Add(new ResidentExtrudedSlice(
                        canonicalId, 0, 0, 0, subSector, mesh.Archetype,
                        obbCe, obbCn, baseY, bodyTop, obbLen, obbWid, obbYaw, PackColor(colour)));
                    DamagedMeshKind dmgKind = StructureDestructionMapping.SelectDamagedMeshKind(
                        initFlags.Stage, canonicalId);
                    Transform3D overlayTransform = BuildExtrudedDamagedTransform(
                        obbCe, obbCn, baseY, bodyTop, obbLen, obbWid, obbYaw,
                        dmgKind, initFlags.BreachVariant, mesh.Archetype, _destructionState);
                    var list = job.InitialOverlays![(int)dmgKind] ??= new List<InitialOverlayItem>();
                    int overlaySlot = list.Count;
                    list.Add(new InitialOverlayItem(dmgKind, overlayTransform, colour, scorchF, true, extIdx));
                    job.InitialStates!.Add((true, extIdx, initFlags.Stage,
                        StructureDestructionMapping.QuantizeScorch(scorchF), dmgKind, overlaySlot));
                    return;
                }
            }
        }

        int vertStart = kind == Kind.Cell ? job.Vertices.Count : 0;
        NetMesh? blockDst = null;
        int blockQuad = 0;
        float qMinX = 0.0f, qMaxX = 0.0f, qMinZ = 0.0f, qMaxZ = 0.0f;
        if (kind == Kind.Block)
        {
            if (job.BlockQuadrants is null)
            {
                job.BlockQuadrants = new NetMesh?[4];
                job.BlockQuadMinX = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
                job.BlockQuadMaxX = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
                job.BlockQuadMinZ = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
                job.BlockQuadMaxZ = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
            }

            float localX = (float)(originEast + sumE / points - centreEast);
            float localZ = (float)-(originNorth + sumN / points - centreNorth);
            blockQuad = (localX >= 0.0f ? 1 : 0) | (localZ >= 0.0f ? 2 : 0);
            blockDst = job.BlockQuadrants[blockQuad] ??= RentNetMesh(16_384);
            qMinX = job.BlockQuadMinX![blockQuad];
            qMaxX = job.BlockQuadMaxX![blockQuad];
            qMinZ = job.BlockQuadMinZ![blockQuad];
            qMaxZ = job.BlockQuadMaxZ![blockQuad];
        }

        List<Vector3> dstVerts = blockDst?.Vertices ?? job.Vertices;
        List<Vector2> dstUv = blockDst?.Uv ?? job.Uv;
        List<Vector2> dstUv2 = blockDst?.Uv2 ?? job.Uv2;
        List<Color> dstColors = blockDst?.Colors ?? job.Colors;
        Vector2 uv2Val = new(bodyTop, scorchF);

        void EmitVertex(Vector3 pos, Vector2 uvCoord)
        {
            dstVerts.Add(pos);
            dstUv.Add(uvCoord);
            dstUv2.Add(uv2Val);
            dstColors.Add(colour);
            if (blockDst is not null)
            {
                if (pos.X < qMinX) qMinX = pos.X;
                if (pos.X > qMaxX) qMaxX = pos.X;
                if (pos.Z < qMinZ) qMinZ = pos.Z;
                if (pos.Z > qMaxZ) qMaxZ = pos.Z;
            }
        }

        Vector3 Local(int index, float y) => new(
            (float)(originEast + mesh.Points[index * 2] - centreEast), y,
            (float)-(originNorth + mesh.Points[index * 2 + 1] - centreNorth));

        // Walls: every ring edge, UV = (metres along the wall, metres above base).
        // Canonicalized to Godot 4 CW outward winding for cull_back.
        int ringStart = 0;
        for (int ringIndex = 0; ringIndex < mesh.RingSizes.Length; ringIndex++)
        {
            int ringSize = mesh.RingSizes[ringIndex];
            if (ringSize < 3)
            {
                ringStart += ringSize;
                continue;
            }

            double area2 = StructureStreamingMath.ComputeRingSignedArea2(mesh.Points, ringStart, ringSize);
            bool flipToCw = StructureStreamingMath.ShouldFlipWallQuadToCw(area2, isHole: ringIndex > 0);
            float along = 0.0f;
            for (int i = 0; i < ringSize; i++)
            {
                int a = ringStart + i;
                int b = ringStart + (i + 1) % ringSize;
                Vector3 a0 = Local(a, baseY), b0 = Local(b, baseY);
                Vector3 a1 = Local(a, topY), b1 = Local(b, topY);
                float length = a0.DistanceTo(b0);
                Vector2 ua0 = new(along, 0.0f);
                Vector2 ub0 = new(along + length, 0.0f);
                Vector2 ub1 = new(along + length, bodyTop);
                Vector2 ua1 = new(along, bodyTop);
                if (flipToCw)
                {
                    EmitVertex(a0, ua0);
                    EmitVertex(b1, ub1);
                    EmitVertex(b0, ub0);
                    EmitVertex(a0, ua0);
                    EmitVertex(a1, ua1);
                    EmitVertex(b1, ub1);
                }
                else
                {
                    EmitVertex(a0, ua0);
                    EmitVertex(b0, ub0);
                    EmitVertex(b1, ub1);
                    EmitVertex(a0, ua0);
                    EmitVertex(b1, ub1);
                    EmitVertex(a1, ua1);
                }
                along += length;
            }

            ringStart += ringSize;
        }

        // Roof: the pre-computed constrained triangulation at the body top, canonicalized to +Y CW.
        for (int t = 0; t + 2 < mesh.Triangles.Length; t += 3)
        {
            Vector3 p0 = Local(mesh.Triangles[t], topY);
            Vector3 p1 = Local(mesh.Triangles[t + 1], topY);
            Vector3 p2 = Local(mesh.Triangles[t + 2], topY);
            if (StructureStreamingMath.ShouldFlipTopFacingToCw(p0.X, p0.Z, p1.X, p1.Z, p2.X, p2.Z))
            {
                (p1, p2) = (p2, p1);
            }

            EmitVertex(p0, new Vector2(p0.X, bodyTop));
            EmitVertex(p1, new Vector2(p1.X, bodyTop));
            EmitVertex(p2, new Vector2(p2.X, bodyTop));
        }

        if (blockDst is not null)
        {
            job.BlockQuadMinX![blockQuad] = qMinX;
            job.BlockQuadMaxX![blockQuad] = qMaxX;
            job.BlockQuadMinZ![blockQuad] = qMinZ;
            job.BlockQuadMaxZ![blockQuad] = qMaxZ;
        }

        if (trackExtruded)
        {
            int vertCount = job.Vertices.Count - vertStart;
            int pos = vertStart;
            int remaining = vertCount;
            bool firstSlice = true;
            uint packed = PackColor(colour);
            while (remaining > 0)
            {
                int surfIdx = pos / MaxVerticesPerSurface;
                int localStart = pos % MaxVerticesPerSurface;
                int chunk = Math.Min(remaining, MaxVerticesPerSurface - localStart);
                int extIdx = job.ExtrudedSlices!.Count;
                job.ExtrudedSlices.Add(new ResidentExtrudedSlice(
                    canonicalId, surfIdx, localStart, chunk, subSector, mesh.Archetype,
                    obbCe, obbCn, baseY, bodyTop, firstSlice ? obbLen : 0.0f, obbWid, obbYaw, packed));
                if (job.InitialHasDamage && scorchF > 0.0f)
                {
                    job.InitialStates!.Add((true, extIdx, DamageStage.Light,
                        StructureDestructionMapping.QuantizeScorch(scorchF), DamagedMeshKind.None, -1));
                }
                pos += chunk;
                remaining -= chunk;
                firstSlice = false;
            }
        }
    }

    private static void AddVertex(Job job, Vector3 position, Vector2 uv, float bodyTop, Color colour,
        float scorch = 0.0f)
    {
        job.Vertices.Add(position);
        job.Uv.Add(uv);
        job.Uv2.Add(new Vector2(bodyTop, scorch));
        job.Colors.Add(colour);
    }

    /// <summary>
    /// Creates the cell node and queues its GPU uploads as small steps (one
    /// MultiMesh or ≤ <see cref="MaxVerticesPerUpload"/> vertices each) so a busy
    /// block never uploads 100k+ vertices in one frame.
    /// </summary>
    private void PrepareCommit(Job job, double centreEast, double centreNorth)
    {
        Request request = job.Decoded.Request;
        PaletteSet palette = PaletteOf(request);
        bool block = request.Kind == Kind.Block;
        if (!_buildNodes.TryGetValue(job.Key, out Node3D? node))
        {
            node = new Node3D
            {
                Name = $"{(block ? "Block" : "Cell")}_{request.X}_{request.Y}",
                Position = new Vector3((float)centreEast, 0.0f, (float)-centreNorth),
            };
            _buildNodes.Add(job.Key, node);
            AddChild(node);
            Globe?.Place(node, centreEast, centreNorth);
        }

        job.Node = node;
        job.CommitSteps = new List<Action>();
        Vector4 fade = CurrentBuildingFade(block);
        // Roads and railways stay visible from 0 m: minor roads (cells) to the L1
        // band, major roads and railways (blocks) to the far band.
        Vector4 networkFade = CurrentNetworkFade(block);
        float size = (float)(block ? _blockSize : _cellSize);
        float agl = TryGetCameraAgl(out float camAgl) && float.IsFinite(camAgl) ? camAgl : _currentAgl;
        float rangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
            block ? EffectiveFarFadeEnd : EffectiveNearFadeEnd, size, agl);
        float networkRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
            block ? EffectiveFarFadeEnd : EffectiveNetworkNearFadeEnd, size, agl);
        float roofBeginHalfDiag = block ? size * 0.75f : 0.0f;
        float fullHalfDiag = size * 0.70710678f;
        VisibilityGroup buildingGroup = block ? VisibilityGroup.BlockBuilding : VisibilityGroup.CellBuilding;
        VisibilityGroup networkGroup = block ? VisibilityGroup.BlockNetwork : VisibilityGroup.CellNetwork;
        job.CommitFade = fade;
        job.CommitRangeEnd = rangeEnd;

        for (int roof = 0; roof < StructureCell.RoofCount; roof++)
        {
            int r = roof;
            int count = job.Filled[r];
            if (count == 0)
            {
                continue;
            }

            job.CommitSteps.Add(() =>
            {
                var multiMesh = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseColors = true,
                    UseCustomData = true,
                    Mesh = _kit[r],
                };
                multiMesh.InstanceCount = count;
                multiMesh.Buffer = job.Buffers[r];
                bool startOpaque = IsNodeStrictlyOpaque(buildingGroup, centreEast, centreNorth, fullHalfDiag, agl);
                var instance = new MultiMeshInstance3D
                {
                    Name = $"Roof{(StructureCell.Roof)r}",
                    Layers = block ? BlockLayer : VisualLayer,
                    Multimesh = multiMesh,
                    MaterialOverride = startOpaque ? palette.InstancedMaterialOpaque : palette.InstancedMaterial,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeEnd = rangeEnd,
                    VisibilityRangeEndMargin = 200.0f,
                };
                instance.SetInstanceShaderParameter("fade", fade);
                node.AddChild(instance);
                job.TrackedGeometries.Add(new TrackedGeometry(
                    instance, buildingGroup, size, roofBeginHalfDiag,
                    centreEast, centreNorth, fullHalfDiag, palette,
                    OpaqueMaterialKind.Instanced, startOpaque));
                if (job.RoofInstances is not null)
                {
                    job.RoofInstances[r] = instance;
                }
                job.Instances += count;
                job.GeometryInstances++;
                job.TrianglesInstanced += (long)count * _kitTriangles[r];
                job.Bytes += job.Buffers[r].Length * sizeof(float);
            });
        }

        if (job.InitialOverlays is not null)
        {
            for (int k = 1; k < job.InitialOverlays.Length; k++)
            {
                List<InitialOverlayItem>? items = job.InitialOverlays[k];
                if (items is null || items.Count == 0)
                {
                    continue;
                }

                DamagedMeshKind kind = (DamagedMeshKind)k;
                job.CommitSteps.Add(() =>
                {
                    int cap = NextOverlayCapacity(items.Count);
                    var layer = CreateOverlayLayer(node, kind, cap, palette, fade, rangeEnd, shadows: false);
                    job.TrackedGeometries.Add(new TrackedGeometry(
                        layer.Instance, VisibilityGroup.CellBuilding, size, 0.0f,
                        centreEast, centreNorth, fullHalfDiag, palette,
                        OpaqueMaterialKind.None, isOpaque: false));
                    layer.Count = items.Count;
                    for (int i = 0; i < items.Count; i++)
                    {
                        InitialOverlayItem item = items[i];
                        WriteOverlayBufferSlot(layer.Buffer, i, item.Transform, item.Colour, item.Scorch);
                        layer.Refs[i] = new OverlayBackRef(item.IsExtruded, item.ItemIndex);
                    }
                    layer.MultiMesh.Buffer = layer.Buffer;
                    layer.MultiMesh.VisibleInstanceCount = items.Count;
                    job.InitialOverlayLayers![(int)kind] = layer;
                    job.Instances += items.Count;
                    job.GeometryInstances++;
                    job.TrianglesInstanced += (long)items.Count * _damagedKitTriangles[(int)kind];
                    job.Bytes += (long)layer.Buffer.Length * sizeof(float);
                });
            }
        }

        GlobeGeodesy.Unit? networkAnchor = Globe?.UnitAt(centreEast, centreNorth);
        if (block)
        {
            job.QuadrantMeshes ??= new List<NetMesh>(12);

            if (job.BlockQuadrants is not null)
            {
                for (int q = 0; q < 4; q++)
                {
                    if (job.BlockQuadrants[q] is not { } qMesh || qMesh.Count < 3)
                    {
                        continue;
                    }

                    job.QuadrantMeshes.Add(qMesh);
                    job.BlockQuadrants[q] = null;
                    float spanX = MathF.Max(0.0f, job.BlockQuadMaxX![q] - job.BlockQuadMinX![q]);
                    float spanZ = MathF.Max(0.0f, job.BlockQuadMaxZ![q] - job.BlockQuadMinZ![q]);
                    float maxSide = MathF.Max(spanX, spanZ);
                    float halfDiag = 0.5f * MathF.Sqrt(spanX * spanX + spanZ * spanZ);
                    double quadCenterEast = centreEast + 0.5 * (job.BlockQuadMinX[q] + job.BlockQuadMaxX[q]);
                    double quadCenterNorth = centreNorth - 0.5 * (job.BlockQuadMinZ[q] + job.BlockQuadMaxZ[q]);
                    float quadRangeBegin = Math.Max(EffectiveNearFadeStart - halfDiag, 0.0f);
                    float quadRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                        EffectiveFarFadeEnd, maxSide, agl);
                    QueueMeshUploads(job, qMesh.Vertices, qMesh.Uv, qMesh.Uv2, qMesh.Colors,
                        $"Blocks_Q{q}", palette.BakedMaterial, fade, false,
                        quadRangeBegin, quadRangeEnd, false, VisibilityGroup.BlockBuilding,
                        networkAnchor, centreEast, centreNorth, maxSide, halfDiag,
                        quadCenterEast, quadCenterNorth, halfDiag, palette, OpaqueMaterialKind.Block);
                }
            }

            QueueNetworkQuadrants(job, job.RoadQuadrants, job.RoadQuadMinX, job.RoadQuadMaxX,
                job.RoadQuadMinZ, job.RoadQuadMaxZ, "Network_Q", _networkRoadMaterial,
                networkFade, networkAnchor, centreEast, centreNorth, agl, OpaqueMaterialKind.NetworkRoad);
            QueueNetworkQuadrants(job, job.BridgeQuadrants, job.BridgeQuadMinX, job.BridgeQuadMaxX,
                job.BridgeQuadMinZ, job.BridgeQuadMaxZ, "Bridges_Q", _networkMaterial,
                networkFade, networkAnchor, centreEast, centreNorth, agl, OpaqueMaterialKind.NetworkBridge);
        }
        else
        {
            QueueMeshUploads(job, job.Vertices, job.Uv, job.Uv2, job.Colors,
                "Extruded", palette.BakedMaterial, fade, false,
                0.0f, rangeEnd, false, buildingGroup,
                null, centreEast, centreNorth, size, 0.0f,
                centreEast, centreNorth, fullHalfDiag, palette, OpaqueMaterialKind.Baked);
            QueueMeshUploads(job, job.Roads.Vertices, job.Roads.Uv, job.Roads.Uv2, job.Roads.Colors,
                "Network", _networkRoadMaterial, networkFade, false, 0.0f, networkRangeEnd, true, networkGroup,
                networkAnchor, centreEast, centreNorth, size, 0.0f,
                centreEast, centreNorth, fullHalfDiag, opaquePalette: null, OpaqueMaterialKind.NetworkRoad);
            QueueMeshUploads(job, job.Bridges.Vertices, job.Bridges.Uv, job.Bridges.Uv2,
                job.Bridges.Colors, "Bridges", _networkMaterial, networkFade, false, 0.0f, networkRangeEnd,
                true, networkGroup, networkAnchor, centreEast, centreNorth, size, 0.0f,
                centreEast, centreNorth, fullHalfDiag, opaquePalette: null, OpaqueMaterialKind.NetworkBridge);
        }
    }

    private bool StepPartitionNetworkQuadrants(
        ref NetMesh source,
        ref NetMesh?[]? quadrants,
        ref float[]? minX,
        ref float[]? maxX,
        ref float[]? minZ,
        ref float[]? maxZ,
        ref int cursor,
        long start,
        double budgetMilliseconds)
    {
        if (source.Count < 3)
        {
            return true;
        }

        const int PartitionVerticesPerStep = 8_192 * 3;
        if (quadrants is null)
        {
            quadrants = new NetMesh?[4];
            minX = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
            maxX = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
            minZ = new[] { float.MaxValue, float.MaxValue, float.MaxValue, float.MaxValue };
            maxZ = new[] { float.MinValue, float.MinValue, float.MinValue, float.MinValue };
            cursor = 0;
        }

        int count = source.Count;
        if (cursor < count)
        {
            int estimatedPerQuad = Math.Max(4_096, count / 4);
            while (cursor < count)
            {
                int end = Math.Min(count, cursor + PartitionVerticesPerStep);
                PartitionQuadrantsChunk(
                    source.Vertices, source.Uv, source.Uv2, source.Colors,
                    cursor, end,
                    quadrants, minX!, maxX!, minZ!, maxZ!, estimatedPerQuad);
                cursor = end;
                if (cursor < count && Elapsed(start) >= budgetMilliseconds)
                {
                    return false;
                }
            }

            ReturnNetMesh(source);
            source = EmptyNetMesh;
        }

        return true;
    }

    private void QueueNetworkQuadrants(
        Job job,
        NetMesh?[]? quadrants,
        float[]? minX,
        float[]? maxX,
        float[]? minZ,
        float[]? maxZ,
        string prefix,
        Material material,
        Vector4 networkFade,
        GlobeGeodesy.Unit? networkAnchor,
        double centreEast,
        double centreNorth,
        float agl,
        OpaqueMaterialKind opaqueKind)
    {
        if (quadrants is null)
        {
            return;
        }

        for (int q = 0; q < 4; q++)
        {
            if (quadrants[q] is not { } qMesh || qMesh.Count < 3)
            {
                continue;
            }

            job.QuadrantMeshes!.Add(qMesh);
            quadrants[q] = null;
            float spanX = MathF.Max(0.0f, maxX![q] - minX![q]);
            float spanZ = MathF.Max(0.0f, maxZ![q] - minZ![q]);
            float maxSide = MathF.Max(spanX, spanZ);
            float halfDiag = 0.5f * MathF.Sqrt(spanX * spanX + spanZ * spanZ);
            double quadCenterEast = centreEast + 0.5 * (minX[q] + maxX[q]);
            double quadCenterNorth = centreNorth - 0.5 * (minZ[q] + maxZ[q]);
            float quadRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                EffectiveFarFadeEnd, maxSide, agl);
            QueueMeshUploads(job, qMesh.Vertices, qMesh.Uv, qMesh.Uv2, qMesh.Colors,
                $"{prefix}{q}", material, networkFade, false,
                0.0f, quadRangeEnd, true, VisibilityGroup.BlockNetwork,
                networkAnchor, centreEast, centreNorth, maxSide, 0.0f,
                quadCenterEast, quadCenterNorth, halfDiag, opaquePalette: null, opaqueKind);
        }
    }

    private void PartitionQuadrantsChunk(
        List<Vector3> srcVerts,
        List<Vector2> srcUv,
        List<Vector2> srcUv2,
        List<Color> srcColors,
        int from,
        int to,
        NetMesh?[] outMeshes,
        float[] minX,
        float[] maxX,
        float[] minZ,
        float[] maxZ,
        int estimatedPerQuad)
    {
        ReadOnlySpan<Vector3> vSpan = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcVerts);
        ReadOnlySpan<Vector2> uvSpan = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcUv);
        ReadOnlySpan<Vector2> uv2Span = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcUv2);
        ReadOnlySpan<Color> cSpan = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(srcColors);

        for (int i = from; i + 2 < to; i += 3)
        {
            Vector3 v0 = vSpan[i];
            Vector3 v1 = vSpan[i + 1];
            Vector3 v2 = vSpan[i + 2];
            float cx = (v0.X + v1.X + v2.X) * (1.0f / 3.0f);
            float cz = (v0.Z + v1.Z + v2.Z) * (1.0f / 3.0f);
            int q = (cx >= 0.0f ? 1 : 0) | (cz >= 0.0f ? 2 : 0);
            NetMesh dst = outMeshes[q] ??= RentNetMesh(estimatedPerQuad);

            dst.Vertices.Add(v0);
            dst.Vertices.Add(v1);
            dst.Vertices.Add(v2);
            dst.Uv.Add(uvSpan[i]);
            dst.Uv.Add(uvSpan[i + 1]);
            dst.Uv.Add(uvSpan[i + 2]);
            dst.Uv2.Add(uv2Span[i]);
            dst.Uv2.Add(uv2Span[i + 1]);
            dst.Uv2.Add(uv2Span[i + 2]);
            dst.Colors.Add(cSpan[i]);
            dst.Colors.Add(cSpan[i + 1]);
            dst.Colors.Add(cSpan[i + 2]);

            float triMinX = MathF.Min(v0.X, MathF.Min(v1.X, v2.X));
            float triMaxX = MathF.Max(v0.X, MathF.Max(v1.X, v2.X));
            float triMinZ = MathF.Min(v0.Z, MathF.Min(v1.Z, v2.Z));
            float triMaxZ = MathF.Max(v0.Z, MathF.Max(v1.Z, v2.Z));
            if (triMinX < minX[q]) minX[q] = triMinX;
            if (triMaxX > maxX[q]) maxX[q] = triMaxX;
            if (triMinZ < minZ[q]) minZ[q] = triMinZ;
            if (triMaxZ > maxZ[q]) maxZ[q] = triMaxZ;
        }
    }

    /// <summary>
    /// Creates one hidden mesh surface per ≤ <see cref="MaxVerticesPerSurface"/>
    /// vertices and patches it with ≤ <see cref="MaxVerticesPerUpload"/>-vertex
    /// region updates over later frames, then shows the single instance. Raw
    /// zero-filled buffers are used so positions and the interleaved colour/UV
    /// attribute buffer stay separate and can both be written by byte offset; the
    /// AABB is computed from the real vertices (a zero-filled surface has none)
    /// in a step of its own, before the allocation.
    /// </summary>
    private void QueueMeshUploads(Job job, List<Vector3> vertices, List<Vector2> uv,
        List<Vector2> uv2, List<Color> colors, string name, Material material, Vector4 fade,
        bool shadows, float rangeBegin, float rangeEnd, bool network, VisibilityGroup visibilityGroup,
        GlobeGeodesy.Unit? anchor, double east, double north, float rangeSizeMeters, float beginHalfDiagMeters,
        double opaqueCenterEast, double opaqueCenterNorth, float opaqueHalfDiagMeters,
        PaletteSet? opaquePalette, OpaqueMaterialKind opaqueKind)
    {
        int surfaceIndex = 0;
        for (int surfaceStart = 0; surfaceStart < vertices.Count;
             surfaceStart += MaxVerticesPerSurface)
        {
            int from = surfaceStart;
            int count = Math.Min(MaxVerticesPerSurface, vertices.Count - surfaceStart);
            string surfaceName = surfaceIndex == 0 ? name : $"{name}_{surfaceIndex}";
            surfaceIndex++;
            job.GeometryInstances++;
            if (network)
            {
                job.TrianglesNetwork += count / 3;
            }
            else
            {
                job.TrianglesBaked += count / 3;
            }

            job.Bytes += count * 44L;
            ArrayMesh? mesh = null;
            MeshInstance3D? instance = null;
            Aabb aabb = default;
            List<Action> steps = job.CommitSteps!;

            if (Globe is { } globe && anchor is { } unit)
            {
                const int projectionSlice = 1024;
                for (int i = from; i < from + count; i += projectionSlice)
                {
                    int first = i, length = Math.Min(projectionSlice, from + count - i);
                    steps.Add(() => globe.ProjectMesh(east, north, unit.Basis,
                        System.Runtime.InteropServices.CollectionsMarshal.AsSpan(vertices).Slice(first, length),
                        scale: unit.MetresPerGridMetre));
                }
            }

            // The bounds scan is its own step: it is the second most expensive
            // part of the old allocation step, and the budget check after it
            // lets the allocation own a fresh frame when the scan overruns.
            steps.Add(() => aabb = SurfaceBounds(vertices, from, count));

            // One frame allocates the surface; the zero data is never rendered
            // because the instance stays hidden until every slice is patched.
            steps.Add(() =>
            {
                mesh = new ArrayMesh();
                var surface = new Godot.Collections.Dictionary
                {
                    { "primitive", (long)RenderingServer.PrimitiveType.Triangles },
                    { "format", (long)_surfaceFormat },
                    { "vertex_data", ZeroBytes(count * _vertexStride) },
                    { "attribute_data", ZeroBytes(count * _attributeStride) },
                    { "vertex_count", count },
                    { "aabb", aabb },
                };
                RenderingServer.MeshAddSurface(mesh.GetRid(), surface);
                mesh.CustomAabb = aabb;
                bool startOpaque = opaqueKind != OpaqueMaterialKind.None
                    && IsNodeStrictlyOpaque(visibilityGroup, opaqueCenterEast, opaqueCenterNorth,
                        opaqueHalfDiagMeters, _currentAgl);
                Material effectiveMaterial = startOpaque
                    ? (ResolveMaterial(opaquePalette, opaqueKind, opaque: true) ?? material)
                    : material;
                instance = new MeshInstance3D
                {
                    Name = surfaceName,
                    Layers = job.Decoded.Request.Kind == Kind.Block ? BlockLayer : VisualLayer,
                    Mesh = mesh,
                    MaterialOverride = effectiveMaterial,
                    CastShadow = shadows
                        ? GeometryInstance3D.ShadowCastingSetting.On
                        : GeometryInstance3D.ShadowCastingSetting.Off,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                    VisibilityRangeBegin = rangeBegin,
                    VisibilityRangeEnd = rangeEnd,
                    VisibilityRangeEndMargin = 200.0f,
                    Visible = false,
                };
                instance.SetInstanceShaderParameter("fade", fade);
                if (!network && job.Decoded.Request.Kind == Kind.Block)
                {
                    instance.SetInstanceShaderParameter("merged_block", true);
                    job.BlockMeshInstances?.Add(instance);
                }
                if (!network && job.Decoded.Request.Kind == Kind.Cell && job.ExtrudedInstances is not null)
                    job.ExtrudedInstances.Add(instance);
                job.TrackedGeometries.Add(new TrackedGeometry(
                    instance, visibilityGroup, rangeSizeMeters, beginHalfDiagMeters,
                    opaqueCenterEast, opaqueCenterNorth, opaqueHalfDiagMeters,
                    opaquePalette, opaqueKind, startOpaque));
                job.Node!.AddChild(instance);
            });

            for (int start = 0; start < count; start += MaxVerticesPerUpload)
            {
                int sliceStart = start;
                int sliceCount = Math.Min(MaxVerticesPerUpload, count - start);
                steps.Add(() =>
                {
                    // Full-slice buffers, so every slice (the short last one of a surface
                    // included) rents the same two arrays; the span overloads upload only
                    // the filled part. An exact-length buffer per slice never recycled.
                    byte[] vertexData = RentBuffer(MaxVerticesPerUpload * _vertexStride);
                    byte[] attributeData = RentBuffer(MaxVerticesPerUpload * _attributeStride);
                    EncodeVertices(vertices, from + sliceStart, sliceCount, vertexData);
                    EncodeAttributes(uv, uv2, colors, from + sliceStart, sliceCount, attributeData);
                    RenderingServer.MeshSurfaceUpdateVertexRegion(mesh!.GetRid(), 0,
                        sliceStart * _vertexStride, vertexData.AsSpan(0, sliceCount * _vertexStride));
                    RenderingServer.MeshSurfaceUpdateAttributeRegion(mesh!.GetRid(), 0,
                        sliceStart * _attributeStride, attributeData.AsSpan(0, sliceCount * _attributeStride));
                    ReturnBuffer(vertexData);
                    ReturnBuffer(attributeData);
                });
            }

            steps.Add(() => instance!.Visible = true);
        }
    }

    /// <summary>
    /// Resolves the raw surface layout once: the same format the old
    /// <c>AddSurfaceFromArrays</c> path produced (positions, RGBA8 colour,
    /// float32 UV/UV2), plus the explicit current-version flag required by
    /// <c>MeshAddSurface</c>.
    /// </summary>
    private void InitSurfaceLayout()
    {
        _surfaceFormat = RenderingServer.ArrayFormat.FormatVertex
            | RenderingServer.ArrayFormat.FormatColor
            | RenderingServer.ArrayFormat.FormatTexUV
            | RenderingServer.ArrayFormat.FormatTexUV2
            | RenderingServer.ArrayFormat.FlagFormatCurrentVersion;
        _vertexStride = (int)RenderingServer.MeshSurfaceGetFormatVertexStride(_surfaceFormat, 0);
        _attributeStride = (int)RenderingServer.MeshSurfaceGetFormatAttributeStride(
            _surfaceFormat, 0);
        _colourOffset = (int)RenderingServer.MeshSurfaceGetFormatOffset(
            _surfaceFormat, 0, (int)Mesh.ArrayType.Color);
        _uvOffset = (int)RenderingServer.MeshSurfaceGetFormatOffset(
            _surfaceFormat, 0, (int)Mesh.ArrayType.TexUV);
        _uv2Offset = (int)RenderingServer.MeshSurfaceGetFormatOffset(
            _surfaceFormat, 0, (int)Mesh.ArrayType.TexUV2);
        if (_vertexStride != 12 || _attributeStride != 20 || _colourOffset != 0
            || _uvOffset != 4 || _uv2Offset != 12)
        {
            GD.PushError($"Structures: unexpected surface layout (vertex {_vertexStride}, "
                         + $"attribute {_attributeStride}, colour {_colourOffset}, "
                         + $"uv {_uvOffset}, uv2 {_uv2Offset}); geometry may be corrupted");
        }
    }

    private static Aabb SurfaceBounds(List<Vector3> vertices, int from, int count)
    {
        Vector3 min = vertices[from], max = min;
        for (int i = 1; i < count; i++)
        {
            Vector3 v = vertices[from + i];
            min = new Vector3(MathF.Min(min.X, v.X), MathF.Min(min.Y, v.Y),
                MathF.Min(min.Z, v.Z));
            max = new Vector3(MathF.Max(max.X, v.X), MathF.Max(max.Y, v.Y),
                MathF.Max(max.Z, v.Z));
        }

        return new Aabb(min, max - min);
    }

    /// <summary>Positions in the renderer's vertex buffer layout (3×float32).</summary>
    private void EncodeVertices(List<Vector3> vertices, int from, int count, byte[] bytes)
    {
        Span<byte> span = bytes;
        for (int i = 0; i < count; i++)
        {
            Vector3 v = vertices[from + i];
            int offset = i * _vertexStride;
            BinaryPrimitives.WriteSingleLittleEndian(span[offset..], v.X);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + 4)..], v.Y);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + 8)..], v.Z);
        }
    }

    /// <summary>
    /// Colour (RGBA8, same truncation as the engine), UV and UV2 (float32) in the
    /// renderer's interleaved attribute buffer layout.
    /// </summary>
    private void EncodeAttributes(List<Vector2> uv, List<Vector2> uv2,
        List<Color> colors, int from, int count, byte[] bytes)
    {
        Span<byte> span = bytes;
        for (int i = 0; i < count; i++)
        {
            int offset = i * _attributeStride;
            Color colour = colors[from + i];
            int c = offset + _colourOffset;
            span[c + 0] = (byte)Math.Clamp(colour.R * 255.0, 0.0, 255.0);
            span[c + 1] = (byte)Math.Clamp(colour.G * 255.0, 0.0, 255.0);
            span[c + 2] = (byte)Math.Clamp(colour.B * 255.0, 0.0, 255.0);
            span[c + 3] = (byte)Math.Clamp(colour.A * 255.0, 0.0, 255.0);
            Vector2 a = uv[from + i], b = uv2[from + i];
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uvOffset)..], a.X);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uvOffset + 4)..], a.Y);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uv2Offset)..], b.X);
            BinaryPrimitives.WriteSingleLittleEndian(span[(offset + _uv2Offset + 4)..], b.Y);
        }
    }

    /// <summary>
    /// Exact-length buffer from the recycling pool. Length must match because the
    /// rendering API infers the write size from <c>byte[].Length</c>.
    /// </summary>
    private byte[] RentBuffer(int length)
    {
        if (_bufferPool.TryGetValue(length, out Stack<byte[]>? free) && free.Count > 0)
        {
            byte[] buffer = free.Pop();
            _pooledBufferBytes -= buffer.Length;
            return buffer;
        }

        return new byte[length];
    }

    /// <summary>
    /// All-zero placeholder data for a new surface. The engine copies it and nothing writes
    /// to it, so one array serves every surface; a fresh exact-length array per surface
    /// (up to 3 MB) never recycled.
    /// </summary>
    private Span<byte> ZeroBytes(int length)
    {
        _zeroBytes ??= new byte[MaxVerticesPerSurface * Math.Max(_vertexStride, _attributeStride)];
        return _zeroBytes.AsSpan(0, length);
    }

    private void ReturnBuffer(byte[] buffer)
    {
        if (buffer.Length < MinPooledBufferBytes)
        {
            return;
        }

        if (!_bufferPool.TryGetValue(buffer.Length, out Stack<byte[]>? free))
        {
            if (_pooledBufferBytes + buffer.Length > PooledBufferBytes)
            {
                return;
            }

            free = new Stack<byte[]>(2);
            _bufferPool[buffer.Length] = free;
        }

        if (free.Count >= MaxPooledPerSize
            || _pooledBufferBytes + buffer.Length > PooledBufferBytes)
        {
            return;
        }

        free.Push(buffer);
        _pooledBufferBytes += buffer.Length;
    }

    private void FinishCommit(Job job, double centreEast, double centreNorth)
    {
        Request request = job.Decoded.Request;
        bool block = request.Kind == Kind.Block;
        if (!_resident.TryGetValue(job.Key, out Resident? resident))
        {
            resident = new Resident
            {
                Node = job.Node!,
                Kind = request.Kind,
                Centre = new Vector2((float)centreEast, (float)centreNorth),
            };
            _resident[job.Key] = resident;
            _buildNodes.Remove(job.Key);
            if (block)
            {
                ResidentBlocks++;
            }
            else
            {
                ResidentCells++;
            }
        }

        // A border cell has one job per owning region; they all add their
        // geometry to the same node and are counted together.
        resident.Instances += job.Instances;
        resident.GeometryInstances += job.GeometryInstances;
        resident.TrianglesInstanced += job.TrianglesInstanced;
        resident.TrianglesBaked += job.TrianglesBaked;
        resident.TrianglesNetwork += job.TrianglesNetwork;
        resident.Bytes += job.Bytes;
        if (job.TrackedGeometries.Count > 0)
        {
            ApplyVisibilityToGeometries(job.TrackedGeometries, updateFadeAndBegin: true);
            double focusE = double.IsNaN(_focusEast) ? centreEast : _focusEast;
            double focusN = double.IsNaN(_focusNorth) ? centreNorth : _focusNorth;
            UpdateOpaqueMaterialsForGeometries(
                job.TrackedGeometries, resident, focusE, focusN, _currentAgl);
            resident.TrackedGeometries.AddRange(job.TrackedGeometries);
            job.TrackedGeometries.Clear();
        }
        ResidentInstances += job.Instances;
        ResidentGeometryInstances += job.GeometryInstances;
        ResidentTrianglesInstanced += job.TrianglesInstanced;
        ResidentTrianglesBaked += job.TrianglesBaked;
        ResidentTrianglesNetwork += job.TrianglesNetwork;
        if (job.Decoded.RoadsideBlock is { } rBlock)
        {
            if (!_roadsideBlocks.TryGetValue(job.Key, out List<RoadsideBlockData>? list))
            {
                list = new List<RoadsideBlockData>(1);
                _roadsideBlocks[job.Key] = list;
            }

            list.Add(rBlock);
            if (Math.Sqrt((centreEast - _focusEast) * (centreEast - _focusEast)
                    + (centreNorth - _focusNorth) * (centreNorth - _focusNorth)) <= 13_000.0)
            {
                RoadsideRevision++;
            }
        }

        if (job.Decoded.RoadsideCell is { } rCell)
        {
            if (!_roadsideCells.TryGetValue(job.Key, out List<RoadsideExclusionIndex>? list))
            {
                list = new List<RoadsideExclusionIndex>(1);
                _roadsideCells[job.Key] = list;
            }

            list.Add(rCell);
            if (Math.Sqrt((centreEast - _focusEast) * (centreEast - _focusEast)
                    + (centreNorth - _focusNorth) * (centreNorth - _focusNorth)) <= 8_000.0)
            {
                RoadsideRevision++;
            }
        }

        if (!block)
        {
            if (job.RawRecords is not null)
            {
                var batch = new CellGeometryBatch
                {
                    CellX = request.X,
                    CellY = request.Y,
                    Palette = PaletteOf(request),
                    Fade = job.CommitFade,
                    RangeEnd = job.CommitRangeEnd,
                    RoofInstances = job.RoofInstances!,
                    RoofBuffers = job.Buffers,
                    RoofCounts = job.Filled,
                    RawRecords = job.RawRecords,
                    ExtrudedInstances = job.ExtrudedInstances is { Count: > 0 }
                        ? job.ExtrudedInstances.ToArray()
                        : Array.Empty<MeshInstance3D>(),
                    ExtrudedUv = job.ExtrudedSlices is { Count: > 0 } ? job.Uv : null,
                    ExtrudedUv2 = job.ExtrudedSlices is { Count: > 0 } ? job.Uv2 : null,
                    ExtrudedColors = job.ExtrudedSlices is { Count: > 0 } ? job.Colors : null,
                    ExtrudedSlices = job.ExtrudedSlices is { Count: > 0 }
                        ? job.ExtrudedSlices.ToArray()
                        : Array.Empty<ResidentExtrudedSlice>(),
                };

                if (job.InitialHasDamage)
                {
                    var index = new StructureCellDamageIndex(batch.RawRecords, batch.ExtrudedSlices)
                    {
                        AppliedRevision = job.InitialRevision,
                        AppliedRazedMask = job.InitialRazedMask,
                    };
                    if (job.InitialStates is not null)
                    {
                        foreach (var st in job.InitialStates)
                        {
                            if (st.IsExtruded)
                            {
                                index.SetExtrudedState(st.ItemIndex, st.Stage, st.Scorch, st.Kind, st.OverlaySlot);
                            }
                            else
                            {
                                index.SetRecordState(st.ItemIndex, st.Stage, st.Scorch, st.Kind, st.OverlaySlot);
                            }
                        }
                    }
                    if (job.InitialOverlayLayers is not null)
                    {
                        Array.Copy(job.InitialOverlayLayers, batch.Overlays, 4);
                    }
                    batch.DamageIndex = index;
                }

                resident.Batches ??= new List<CellGeometryBatch>(1);
                resident.Batches.Add(batch);

                if (_visualProof && request.X == 0 && request.Y == -3 && _destructionState is not null)
                {
                    ApplyVisualProofPattern(job.Decoded.Data!, request.X, request.Y);
                }
                else if (_destructionState is not null
                    && (_destructionState.GetCellRevision(request.X, request.Y) != batch.AppliedRevision
                        || !_destructionState.GetRazedMask(request.X, request.Y).Equals(batch.AppliedRazedMask)))
                {
                    EnqueueDirtyCell(request.X, request.Y, job.Key);
                }

                if (_destructionState is not null || _destructionSync is not null)
                {
                    StructureBlockDamageMask.CellToBlock(request.X, request.Y, out int bx, out int by, out _, out _);
                    long bKey = Key(Kind.Block, bx, by);
                    if (_resident.ContainsKey(bKey) && HasAnyBlockDamage(bx, by))
                    {
                        EnqueueDirtyBlock(bx, by, bKey);
                    }
                }
            }

            UpdateShadows();
        }
        else if (job.BlockMeshInstances is not null && job.BlockTowers is not null)
        {
            var blockBatch = new BlockGeometryBatch
            {
                BlockX = request.X,
                BlockY = request.Y,
                Palette = PaletteOf(request),
                RoofInstances = job.RoofInstances!,
                RoofBuffers = job.Buffers,
                BlockMeshInstances = job.BlockMeshInstances,
                Towers = job.BlockTowers,
            };
            resident.BlockBatches ??= new List<BlockGeometryBatch>(1);
            resident.BlockBatches.Add(blockBatch);

            if (HasAnyBlockDamage(request.X, request.Y))
            {
                EnqueueDirtyBlock(request.X, request.Y, job.Key);
            }
        }

        bool retainExtrudedAttrs = !block && job.RawRecords is not null && job.ExtrudedSlices is { Count: > 0 };
        ReturnJobBuffers(job, retainExtrudedAttrs);
    }

    private List<Vector3> RentVec3(int capacity)
    {
        if (capacity <= 0)
        {
            return new List<Vector3>(0);
        }

        BoundedPool<List<Vector3>> pool = capacity <= SmallScratchPoolThreshold ? _smallVec3Pool : _largeVec3Pool;
        if (pool.TryRent(out List<Vector3>? list) && list is not null)
        {
            if (list.Capacity < capacity)
            {
                list.Capacity = capacity;
            }
            return list;
        }

        return new List<Vector3>(capacity);
    }

    private void ReturnVec3(List<Vector3> list)
    {
        if (ReferenceEquals(list, EmptyVec3))
        {
            return;
        }

        int cap = list.Capacity;
        list.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallVec3Pool : _largeVec3Pool).Return(list);
    }

    private List<Vector2> RentVec2(int capacity)
    {
        if (capacity <= 0)
        {
            return new List<Vector2>(0);
        }

        BoundedPool<List<Vector2>> pool = capacity <= SmallScratchPoolThreshold ? _smallVec2Pool : _largeVec2Pool;
        if (pool.TryRent(out List<Vector2>? list) && list is not null)
        {
            if (list.Capacity < capacity)
            {
                list.Capacity = capacity;
            }
            return list;
        }

        return new List<Vector2>(capacity);
    }

    private void ReturnVec2(List<Vector2> list)
    {
        if (ReferenceEquals(list, EmptyVec2))
        {
            return;
        }

        int cap = list.Capacity;
        list.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallVec2Pool : _largeVec2Pool).Return(list);
    }

    private List<Color> RentColor(int capacity)
    {
        if (capacity <= 0)
        {
            return new List<Color>(0);
        }

        BoundedPool<List<Color>> pool = capacity <= SmallScratchPoolThreshold ? _smallColorPool : _largeColorPool;
        if (pool.TryRent(out List<Color>? list) && list is not null)
        {
            if (list.Capacity < capacity)
            {
                list.Capacity = capacity;
            }
            return list;
        }

        return new List<Color>(capacity);
    }

    private void ReturnColor(List<Color> list)
    {
        if (ReferenceEquals(list, EmptyColor))
        {
            return;
        }

        int cap = list.Capacity;
        list.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallColorPool : _largeColorPool).Return(list);
    }

    private NetMesh RentNetMesh(int capacity)
    {
        if (capacity <= 0)
        {
            return new NetMesh(0);
        }

        BoundedPool<NetMesh> pool = capacity <= SmallScratchPoolThreshold ? _smallNetMeshPool : _largeNetMeshPool;
        if (pool.TryRent(out NetMesh? mesh) && mesh is not null)
        {
            mesh.EnsureCapacity(capacity);
            return mesh;
        }

        return new NetMesh(capacity);
    }

    private void ReturnNetMesh(NetMesh mesh)
    {
        if (ReferenceEquals(mesh, EmptyNetMesh))
        {
            return;
        }

        int cap = mesh.Vertices.Capacity;
        mesh.Clear();
        if (cap == 0)
        {
            return;
        }

        (cap <= SmallScratchPoolThreshold ? _smallNetMeshPool : _largeNetMeshPool).Return(mesh);
    }

    private static void ReturnDecodedWaterArrays(Decoded decoded)
    {
        if (decoded.RecordInWater is { } rw)
        {
            decoded.RecordInWater = null;
            ArrayPool<bool>.Shared.Return(rw);
        }

        if (decoded.MeshInWater is { } mw)
        {
            decoded.MeshInWater = null;
            ArrayPool<bool>.Shared.Return(mw);
        }
    }

    private void ReturnDecodedBuffers(Decoded decoded)
    {
        ReturnVec3(decoded.Vertices);
        ReturnVec2(decoded.Uv);
        ReturnVec2(decoded.Uv2);
        ReturnColor(decoded.Colors);
        ReturnNetMesh(decoded.Roads);
        ReturnNetMesh(decoded.Bridges);
        ReturnDecodedWaterArrays(decoded);
    }

    private void ReturnJobBuffers(Job job, bool retainExtrudedAttrs)
    {
        ReturnDecodedWaterArrays(job.Decoded);
        ReturnVec3(job.Vertices);
        job.Vertices = EmptyVec3;
        if (!retainExtrudedAttrs)
        {
            ReturnVec2(job.Uv);
            ReturnVec2(job.Uv2);
            ReturnColor(job.Colors);
        }
        job.Uv = EmptyVec2;
        job.Uv2 = EmptyVec2;
        job.Colors = EmptyColor;

        ReturnNetMesh(job.Roads);
        job.Roads = EmptyNetMesh;
        ReturnNetMesh(job.Bridges);
        job.Bridges = EmptyNetMesh;

        ReturnQuadrantMeshes(job.BlockQuadrants);
        ReturnQuadrantMeshes(job.RoadQuadrants);
        ReturnQuadrantMeshes(job.BridgeQuadrants);

        if (job.QuadrantMeshes is { } quads)
        {
            for (int i = 0; i < quads.Count; i++)
            {
                ReturnNetMesh(quads[i]);
            }
            quads.Clear();
        }
    }

    private void ReturnQuadrantMeshes(NetMesh?[]? quads)
    {
        if (quads is null)
        {
            return;
        }

        for (int q = 0; q < quads.Length; q++)
        {
            if (quads[q] is { } qMesh)
            {
                ReturnNetMesh(qMesh);
                quads[q] = null;
            }
        }
    }

    // ------------------------------------------------------------------ destruction mutation

    internal bool TryGetFocus(out double east, out double north)
    {
        if (double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            east = 0.0;
            north = 0.0;
            return false;
        }

        east = _focusEast;
        north = _focusNorth;
        return true;
    }

    internal int CollectSmokeCandidates(
        double focusEastM,
        double focusNorthM,
        double maxRangeM,
        Span<SmokeCandidate> dest)
    {
        if (_destructionState is null || dest.Length == 0)
        {
            return 0;
        }

        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];
        int written = 0;
        double maxRangeSq = maxRangeM * maxRangeM;

        foreach ((long key, Resident resident) in _resident)
        {
            if (resident.Kind != Kind.Cell || resident.Batches is null)
            {
                continue;
            }

            (int cx, int cy) = Unkey(key);
            if (_destructionState.GetCellRevision(cx, cy) == 0)
            {
                continue;
            }

            double originE = cx * _cellSize;
            double originN = cy * _cellSize;
            double centreE = originE + _cellSize * 0.5;
            double centreN = originN + _cellSize * 0.5;
            double dce = centreE - focusEastM;
            double dcn = centreN - focusNorthM;
            if (dce * dce + dcn * dcn > (maxRangeM + _cellSize) * (maxRangeM + _cellSize))
            {
                continue;
            }

            int sampleCount = _destructionState.CopyCellBuildingDamageSamples(cx, cy, _blockSampleScratch);
            if (sampleCount == 0)
            {
                continue;
            }

            for (int b = 0; b < resident.Batches.Count && written < dest.Length; b++)
            {
                CellGeometryBatch batch = resident.Batches[b];
                StructureCellDamageIndex? index = batch.DamageIndex;
                for (int i = 0; i < sampleCount && written < dest.Length; i++)
                {
                    CellBuildingDamageSample sample = _blockSampleScratch[i];
                    if (sample.Flags.Fire != FireState.ActiveFire && sample.Flags.Fire != FireState.Smouldering)
                    {
                        continue;
                    }

                    if (index is not null && index.FindRecordRange(sample.CanonicalId, out int rStart, out int rCount) && rCount > 0)
                    {
                        int recIdx = index.GetIdSortedRecordIndex(rStart);
                        ref readonly ResidentRecordRef rec = ref index.GetRecord(recIdx);
                        if (rec.IsSkipped)
                        {
                            continue;
                        }

                        index.GetRecordState(recIdx, out DamageStage curStage, out _, out DamagedMeshKind overlayKind, out int overlaySlot);
                        Vector3 origin;
                        float topH;
                        if (curStage >= DamageStage.Gutted
                            && overlayKind != DamagedMeshKind.None
                            && overlaySlot >= 0
                            && batch.Overlays[(int)overlayKind] is { } layer
                            && overlaySlot < layer.Count)
                        {
                            ReadBufferInstance(layer.Buffer, overlaySlot * FloatsPerInstance,
                                out _, out Vector3 yAxis, out _, out origin, out _);
                            topH = MathF.Max(2.0f, MathF.Abs(yAxis.Y));
                        }
                        else
                        {
                            ReadBufferInstance(batch.RoofBuffers[rec.Roof], rec.Slot * FloatsPerInstance,
                                out _, out Vector3 yAxis, out _, out origin, out _);
                            topH = MathF.Max(2.0f, MathF.Abs(yAxis.Y));
                        }

                        double e = centreE + origin.X;
                        double n = centreN - origin.Z;
                        dest[written++] = new SmokeCandidate(
                            cx, cy, rec.SubSector, e, n, origin.Y, topH,
                            sample.Flags.Stage, sample.Flags.Fire, sample.CanonicalId, IsLandmark: false);
                        continue;
                    }

                    if (index is not null && index.FindExtrudedRange(sample.CanonicalId, out int eStart, out int eCount) && eCount > 0)
                    {
                        int extIdx = index.GetIdSortedExtrudedIndex(eStart);
                        ref readonly ResidentExtrudedSlice slice = ref index.GetExtrudedSlice(extIdx);
                        double e = centreE + slice.CentreEastOffset;
                        double n = centreN + slice.CentreNorthOffset;
                        dest[written++] = new SmokeCandidate(
                            cx, cy, slice.SubSector, e, n, slice.BaseY, slice.BodyTop,
                            sample.Flags.Stage, sample.Flags.Fire, sample.CanonicalId, IsLandmark: false);
                        continue;
                    }

                    if (sample.HasLocalSubSector)
                    {
                        int sx = sample.SubSector & 0x0F;
                        int sy = (sample.SubSector >> 4) & 0x0F;
                        double e = originE + (sx + 0.5) * WorldDestructionState.SubSectorSizeMeters;
                        double n = originN + (sy + 0.5) * WorldDestructionState.SubSectorSizeMeters;
                        double g = _map.HeightAt(e, n);
                        dest[written++] = new SmokeCandidate(
                            cx, cy, sample.SubSector, e, n, g, 8.0f,
                            sample.Flags.Stage, sample.Flags.Fire, sample.CanonicalId, IsLandmark: false);
                    }
                }
            }
        }

        if (_destructionState.LandmarkRevision > 0)
        {
            for (int i = 0; i < _landmarks.Count && written < dest.Length; i++)
            {
                Landmark lm = _landmarks[i];
                if (DestructionConfig.IsDeferredStructureKind(lm.Kind))
                {
                    continue;
                }

                BuildingDamageFlags lmFlags = _destructionState.GetLandmarkFlags(lm.Key);
                if (lmFlags.Fire != FireState.ActiveFire && lmFlags.Fire != FireState.Smouldering)
                {
                    continue;
                }

                double de = lm.Centre.X - focusEastM;
                double dn = lm.Centre.Y - focusNorthM;
                if (de * de + dn * dn > maxRangeSq)
                {
                    continue;
                }

                double g = _map.HeightAt(lm.Centre.X, lm.Centre.Y);
                float topH = lmFlags.Stage == DamageStage.Rubble ? 3.0f : MathF.Max(6.0f, lm.Height * 0.72f);
                dest[written++] = new SmokeCandidate(
                    0, 0, 0, lm.Centre.X, lm.Centre.Y, g, topH,
                    lmFlags.Stage, lmFlags.Fire, lm.Key, IsLandmark: true);
            }
        }

        return written;
    }

    private bool HasAnyBlockDamage(int blockX, int blockY)
    {
        if (_destructionSync is not null
            && _destructionSync.BlockSummaries.ContainsKey(StructureIdentity.PackCellKey(blockX, blockY)))
        {
            return true;
        }

        return _destructionState is not null && _destructionState.HasAnyCellDamageInBlock(blockX, blockY);
    }

    private bool ProcessDirtyBlockQueue(long frameStart, double budgetMs)
    {
        if (_dirtyBlockQueue.Count == 0 || (_destructionState is null && _destructionSync is null))
        {
            return false;
        }

        _blockMaskScratch ??= new byte[StructureBlockDamageMask.MaskByteCount];
        _blockSampleScratch ??= new CellBuildingDamageSample[WorldDestructionState.DefaultMaxTrackedPerCell];

        bool didWork = false;
        while (_dirtyBlockQueue.Count > 0)
        {
            if (Elapsed(frameStart) >= budgetMs)
            {
                break;
            }

            (int bx, int by, long key) = _dirtyBlockQueue.Dequeue();
            _dirtyBlockSet.Remove(key);

            if (!_resident.TryGetValue(key, out Resident? resident) || resident.BlockBatches is null)
            {
                continue;
            }

            for (int b = 0; b < resident.BlockBatches.Count; b++)
            {
                ApplyBlockBatchDamage(resident.BlockBatches[b], bx, by);
                didWork = true;
            }
        }

        return didWork;
    }

    private void ApplyBlockBatchDamage(BlockGeometryBatch batch, int blockX, int blockY)
    {
        NetStructureBlockSummary summary = default;
        bool hasSummary = _destructionSync is not null
            && _destructionSync.BlockSummaries.TryGetValue(
                StructureIdentity.PackCellKey(blockX, blockY), out summary);

        // Collect exact resident building damage footprints from loaded 2 km cells inside this block.
        _residentBlockDamageScratch.Clear();
        double blockOriginE = blockX * _blockSize;
        double blockOriginN = blockY * _blockSize;
        int baseCx = blockX * 4;
        int baseCy = blockY * 4;
        if (_destructionState is not null)
        {
            for (int ly = 0; ly < 4; ly++)
            {
                for (int lx = 0; lx < 4; lx++)
                {
                    int cx = baseCx + lx;
                    int cy = baseCy + ly;
                    if (_destructionState.GetCellRevision(cx, cy) == 0)
                    {
                        continue;
                    }

                    long cellKey = Key(Kind.Cell, cx, cy);
                    if (!_resident.TryGetValue(cellKey, out Resident? cellRes) || cellRes.Batches is null)
                    {
                        continue;
                    }

                    int sampleCount = _destructionState.CopyCellBuildingDamageSamples(cx, cy, _blockSampleScratch!);
                    if (sampleCount == 0)
                    {
                        continue;
                    }

                    double cellCentreE = cx * _cellSize + _cellSize * 0.5;
                    double cellCentreN = cy * _cellSize + _cellSize * 0.5;
                    for (int cb = 0; cb < cellRes.Batches.Count; cb++)
                    {
                        CellGeometryBatch cellBatch = cellRes.Batches[cb];
                        StructureCellDamageIndex? idx = cellBatch.DamageIndex;
                        if (idx is null)
                        {
                            continue;
                        }

                        for (int i = 0; i < sampleCount; i++)
                        {
                            CellBuildingDamageSample sample = _blockSampleScratch![i];
                            if (sample.Flags.Stage == DamageStage.Intact)
                            {
                                continue;
                            }

                            if (idx.FindRecordRange(sample.CanonicalId, out int rStart, out int rCount) && rCount > 0)
                            {
                                int recIdx = idx.GetIdSortedRecordIndex(rStart);
                                ref readonly ResidentRecordRef rec = ref idx.GetRecord(recIdx);
                                if (!rec.IsSkipped)
                                {
                                    idx.GetRecordState(recIdx, out DamageStage st, out _, out DamagedMeshKind oKind, out int oSlot);
                                    Vector3 origin;
                                    if (st >= DamageStage.Gutted && oKind != DamagedMeshKind.None && oSlot >= 0
                                        && cellBatch.Overlays[(int)oKind] is { } layer && oSlot < layer.Count)
                                    {
                                        ReadBufferInstance(layer.Buffer, oSlot * FloatsPerInstance,
                                            out _, out _, out _, out origin, out _);
                                    }
                                    else
                                    {
                                        ReadBufferInstance(cellBatch.RoofBuffers[rec.Roof], rec.Slot * FloatsPerInstance,
                                            out _, out _, out _, out origin, out _);
                                    }

                                    float eInBlock = (float)(cellCentreE + origin.X - blockOriginE);
                                    float nInBlock = (float)(cellCentreN - origin.Z - blockOriginN);
                                    _residentBlockDamageScratch.Add(new ResidentBlockBuildingDamage(
                                        eInBlock, nInBlock, 12.0f, sample.Flags.Stage));
                                }
                            }
                            else if (idx.FindExtrudedRange(sample.CanonicalId, out int eStart, out int eCount) && eCount > 0)
                            {
                                ref readonly ResidentExtrudedSlice slice = ref idx.GetExtrudedSlice(
                                    idx.GetIdSortedExtrudedIndex(eStart));
                                float eInBlock = (float)(cellCentreE + slice.CentreEastOffset - blockOriginE);
                                float nInBlock = (float)(cellCentreN + slice.CentreNorthOffset - blockOriginN);
                                float rad = MathF.Max(slice.Length, slice.Width) * 0.5f;
                                _residentBlockDamageScratch.Add(new ResidentBlockBuildingDamage(
                                    eInBlock, nInBlock, rad, sample.Flags.Stage));
                            }
                        }
                    }
                }
            }
        }

        ReadOnlySpan<ResidentBlockBuildingDamage> residentSpan =
            System.Runtime.InteropServices.CollectionsMarshal.AsSpan(_residentBlockDamageScratch);
        bool hasMask = StructureBlockDamageMask.RasterizeBlockMask(
            blockX,
            blockY,
            _destructionState,
            in summary,
            hasSummary,
            residentSpan,
            _blockMaskScratch!,
            _blockSampleScratch!);

        if (hasMask)
        {
            batch.MaskBytes ??= new byte[StructureBlockDamageMask.MaskByteCount];
            Buffer.BlockCopy(_blockMaskScratch!, 0, batch.MaskBytes, 0, StructureBlockDamageMask.MaskByteCount);
            if (batch.MaskImage is null)
            {
                batch.MaskImage = Image.CreateFromData(
                    StructureBlockDamageMask.MaskSize,
                    StructureBlockDamageMask.MaskSize,
                    useMipmaps: false,
                    Image.Format.R8,
                    batch.MaskBytes);
                batch.MaskTexture = ImageTexture.CreateFromImage(batch.MaskImage);
                batch.DamagedMaterial = (ShaderMaterial)batch.Palette.BakedMaterial.Duplicate();
                batch.DamagedMaterial.SetShaderParameter("has_damage_mask", true);
                batch.DamagedMaterial.SetShaderParameter("block_damage_mask", batch.MaskTexture);
                for (int i = 0; i < batch.BlockMeshInstances.Count; i++)
                {
                    batch.BlockMeshInstances[i].MaterialOverride = batch.DamagedMaterial;
                }
            }
            else
            {
                batch.MaskImage.SetData(
                    StructureBlockDamageMask.MaskSize,
                    StructureBlockDamageMask.MaskSize,
                    useMipmaps: false,
                    Image.Format.R8,
                    batch.MaskBytes);
                batch.MaskTexture!.Update(batch.MaskImage);
            }

            batch.HasMaskApplied = true;
        }

        // Hide any destroyed L2 church towers inside this 8 km block.
        for (int i = 0; i < batch.Towers.Count; i++)
        {
            BlockTowerRef tower = batch.Towers[i];
            if (tower.Hidden)
            {
                continue;
            }

            if (StructureBlockDamageMask.IsL2ChurchTowerDestroyed(
                    blockX, blockY, tower.CanonicalId,
                    tower.EastInBlockM, tower.NorthInBlockM,
                    _destructionState, in summary, hasSummary))
            {
                int o = tower.Slot * FloatsPerInstance;
                Array.Clear(batch.RoofBuffers[tower.Roof], o, 12);
                batch.RoofInstances[tower.Roof]?.Multimesh?.SetInstanceTransform(tower.Slot, ZeroTransform);
                tower.Hidden = true;
            }
        }

        if (hasSummary)
        {
            batch.AppliedSummaryRev = summary.BlockRev;
        }
    }

    private bool ProcessDirtyDamageQueue(long frameStart, double budgetMs)
    {
        if (_destructionState is null || _dirtyDamageQueue.Count == 0)
        {
            return false;
        }

        _wireScratch ??= new BuildingWireEntry[WorldDestructionState.DefaultMaxTrackedPerCell];
        _razedSectorScratch ??= new int[RazedSectorMask.SectorCount];

        bool didWork = false;
        while (_dirtyDamageQueue.Count > 0)
        {
            if (Elapsed(frameStart) >= budgetMs)
            {
                break;
            }

            (int cellX, int cellY, long key) = _dirtyDamageQueue.Peek();
            if (!_resident.TryGetValue(key, out Resident? resident) || resident.Batches is null)
            {
                _dirtyDamageQueue.Dequeue();
                _dirtyDamageSet.Remove(key);
                continue;
            }

            bool allBatchesDone = true;
            for (int b = 0; b < resident.Batches.Count; b++)
            {
                CellGeometryBatch batch = resident.Batches[b];
                if (!ApplyCellBatchDamage(resident, batch, cellX, cellY, frameStart, budgetMs, ref didWork))
                {
                    allBatchesDone = false;
                    break;
                }
            }

            if (!allBatchesDone)
            {
                break;
            }

            _dirtyDamageQueue.Dequeue();
            _dirtyDamageSet.Remove(key);

            // Re-check in case CellUpdated arrived while this cell was partially in flight.
            uint latestRev = _destructionState.GetCellRevision(cellX, cellY);
            RazedSectorMask latestMask = _destructionState.GetRazedMask(cellX, cellY);
            for (int b = 0; b < resident.Batches.Count; b++)
            {
                CellGeometryBatch batch = resident.Batches[b];
                if (batch.AppliedRevision != latestRev || !batch.AppliedRazedMask.Equals(latestMask))
                {
                    EnqueueDirtyCell(cellX, cellY, key);
                    break;
                }
            }
        }

        return didWork;
    }

    private bool ApplyCellBatchDamage(
        Resident resident,
        CellGeometryBatch batch,
        int cellX,
        int cellY,
        long frameStart,
        double budgetMs,
        ref bool didWork)
    {
        uint targetRev = _destructionState!.GetCellRevision(cellX, cellY);
        RazedSectorMask targetMask = _destructionState.GetRazedMask(cellX, cellY);
        if (targetRev == batch.AppliedRevision && targetMask.Equals(batch.AppliedRazedMask))
        {
            return true;
        }

        if (batch.DamageIndex is null)
        {
            batch.DamageIndex = new StructureCellDamageIndex(batch.RawRecords, batch.ExtrudedSlices);
            didWork = true;
            if (Elapsed(frameStart) >= budgetMs)
            {
                return false;
            }
        }
        StructureCellDamageIndex index = batch.DamageIndex;

        Span<int> roofMutations = stackalloc int[StructureCell.RoofCount];
        Span<(int Roof, int Slot)> singleRoofSlot = stackalloc (int, int)[StructureCell.RoofCount];

        // Step A: Newly promoted 125 m razed sub-sectors (O(records in sub-sector)).
        if (!targetMask.Equals(batch.AppliedRazedMask))
        {
            int newlyRazedCount = index.CollectNewlyRazedSubSectors(in targetMask, _razedSectorScratch!);
            for (int p = batch.DirtyRazedPos; p < newlyRazedCount; p++)
            {
                int subSector = _razedSectorScratch![p];
                index.GetSubSectorRange(subSector, out int sStart, out int sCount);
                for (int k = batch.DirtyRazedRecordCursor; k < sCount; k++)
                {
                    int recIdx = index.GetSubSectorRecordIndex(sStart + k);
                    ulong id = index.GetRecord(recIdx).CanonicalId;
                    BuildingDamageFlags razedFlags = WorldDestructionState.RazedBuildingFlags(id);
                    ApplyRecordDamage(resident, batch, index, recIdx, razedFlags, roofMutations, singleRoofSlot);
                    didWork = true;

                    if ((k & 3) == 3 && Elapsed(frameStart) >= budgetMs)
                    {
                        FlushRoofMutations(batch, roofMutations, singleRoofSlot);
                        batch.DirtyRazedPos = p;
                        batch.DirtyRazedRecordCursor = k + 1;
                        return false;
                    }
                }

                batch.DirtyRazedRecordCursor = sCount;

                for (int e = batch.DirtyRazedExtrudedCursor; e < index.ExtrudedCount; e++)
                {
                    if (index.GetExtrudedSlice(e).SubSector == subSector)
                    {
                        ulong id = index.GetExtrudedSlice(e).CanonicalId;
                        BuildingDamageFlags razedFlags = WorldDestructionState.RazedBuildingFlags(id);
                        ApplyExtrudedDamage(resident, batch, index, e, razedFlags);
                        didWork = true;
                        if (Elapsed(frameStart) >= budgetMs)
                        {
                            FlushRoofMutations(batch, roofMutations, singleRoofSlot);
                            batch.DirtyRazedPos = p;
                            batch.DirtyRazedExtrudedCursor = e + 1;
                            return false;
                        }
                    }
                }

                batch.DirtyRazedRecordCursor = 0;
                batch.DirtyRazedExtrudedCursor = 0;

                if (Elapsed(frameStart) >= budgetMs)
                {
                    FlushRoofMutations(batch, roofMutations, singleRoofSlot);
                    batch.DirtyRazedPos = p + 1;
                    return false;
                }
            }

            batch.AppliedRazedMask = targetMask;
            batch.DirtyRazedPos = 0;
            batch.DirtyRazedRecordCursor = 0;
            batch.DirtyRazedExtrudedCursor = 0;
        }

        // Step B: Individual non-default tracked buildings in this cell.
        int wireCount = _destructionState.CopyCellWireEntries(cellX, cellY, _wireScratch!);
        for (int i = batch.DirtyWireCursor; i < wireCount; i++)
        {
            BuildingWireEntry entry = _wireScratch![i];
            if (index.FindRecordRange(entry.Id, out int rStart, out int rCount))
            {
                for (int r = 0; r < rCount; r++)
                {
                    int recIdx = index.GetIdSortedRecordIndex(rStart + r);
                    ApplyRecordDamage(resident, batch, index, recIdx, entry.Flags, roofMutations, singleRoofSlot);
                    didWork = true;
                }
            }

            if (index.FindExtrudedRange(entry.Id, out int eStart, out int eCount))
            {
                for (int e = 0; e < eCount; e++)
                {
                    int extIdx = index.GetIdSortedExtrudedIndex(eStart + e);
                    ApplyExtrudedDamage(resident, batch, index, extIdx, entry.Flags);
                    didWork = true;
                }
            }

            if ((i & 3) == 3 && Elapsed(frameStart) >= budgetMs)
            {
                FlushRoofMutations(batch, roofMutations, singleRoofSlot);
                batch.DirtyWireCursor = i + 1;
                return false;
            }
        }

        FlushRoofMutations(batch, roofMutations, singleRoofSlot);
        batch.DirtyWireCursor = 0;
        batch.AppliedRevision = targetRev;

        StructureBlockDamageMask.CellToBlock(cellX, cellY, out int bx, out int by, out _, out _);
        long bKey = Key(Kind.Block, bx, by);
        if (_resident.ContainsKey(bKey))
        {
            EnqueueDirtyBlock(bx, by, bKey);
        }

        return true;
    }

    private void FlushRoofMutations(
        CellGeometryBatch batch,
        Span<int> roofMutations,
        Span<(int Roof, int Slot)> singleRoofSlot)
    {
        for (int r = 0; r < StructureCell.RoofCount; r++)
        {
            int mutCount = roofMutations[r];
            if (mutCount <= 0)
            {
                continue;
            }

            // For large bulk changes in one roof (e.g. razed sector collapse >= 48 slots),
            // upload the contiguous buffer once instead of issuing dozens of C++ calls.
            if (mutCount >= 48 && batch.RoofInstances[r]?.Multimesh is { } mm)
            {
                mm.Buffer = batch.RoofBuffers[r];
            }
            roofMutations[r] = 0;
        }
    }

    private void ApplyRecordDamage(
        Resident resident,
        CellGeometryBatch batch,
        StructureCellDamageIndex index,
        int recordIndex,
        BuildingDamageFlags flags,
        Span<int> roofMutations,
        Span<(int Roof, int Slot)> singleRoofSlot)
    {
        ref readonly ResidentRecordRef rec = ref index.GetRecord(recordIndex);
        if (rec.IsSkipped)
        {
            return;
        }

        DamageStage targetStage = flags.Stage;
        float scorchF = StructureDestructionMapping.ScorchFactor(flags);
        byte targetScorch = StructureDestructionMapping.QuantizeScorch(scorchF);
        index.GetRecordState(recordIndex, out DamageStage curStage, out byte curScorch,
            out DamagedMeshKind curKind, out int curOverlaySlot);
        if (targetStage < curStage)
        {
            targetStage = curStage;
        }

        if (targetStage == curStage && targetScorch == curScorch)
        {
            return;
        }

        if (targetStage == DamageStage.Intact)
        {
            return;
        }

        MultiMesh? roofMM = batch.RoofInstances[rec.Roof]?.Multimesh;
        float[] roofBuffer = batch.RoofBuffers[rec.Roof];
        int o = rec.Slot * FloatsPerInstance;

        if (targetStage == DamageStage.Light)
        {
            roofBuffer[o + 17] = scorchF;
            roofMutations[rec.Roof]++;
            if (roofMM is not null && roofMutations[rec.Roof] < 48)
            {
                roofMM.SetInstanceCustomData(rec.Slot, new Color(roofBuffer[o + 16], scorchF, 0.0f, 0.0f));
            }
            index.SetRecordState(recordIndex, DamageStage.Light, targetScorch, DamagedMeshKind.None, -1);
            return;
        }

        DamagedMeshKind targetKind = StructureDestructionMapping.SelectDamagedMeshKind(
            targetStage, rec.CanonicalId);

        if (curStage < DamageStage.Gutted)
        {
            ReadBufferInstance(roofBuffer, o, out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
                out Vector3 origin, out Color colour);

            // Collapse intact instance in the roof MultiMesh.
            Array.Clear(roofBuffer, o, 12);
            roofMutations[rec.Roof]++;
            if (roofMM is not null && roofMutations[rec.Roof] < 48)
            {
                roofMM.SetInstanceTransform(rec.Slot, ZeroTransform);
            }

            Transform3D overlayTransform = BuildDamagedTransform(
                xAxis, yAxis, zAxis, origin, targetKind, flags.BreachVariant,
                rec.Archetype, _destructionState!);
            int newSlot = AddOverlayInstance(
                resident, batch, targetKind, overlayTransform, colour, scorchF,
                isExtruded: false, itemIndex: recordIndex);
            index.SetRecordState(recordIndex, targetStage, targetScorch, targetKind, newSlot);
            return;
        }

        if (curKind == targetKind && curOverlaySlot >= 0)
        {
            DamageOverlayLayer? layer = batch.Overlays[(int)curKind];
            if (layer is not null && curOverlaySlot < layer.Count)
            {
                int oo = curOverlaySlot * FloatsPerInstance;
                layer.Buffer[oo + 17] = scorchF;
                layer.MultiMesh.SetInstanceCustomData(curOverlaySlot, new Color(0.0f, scorchF, 0.0f, 0.0f));
                index.SetRecordState(recordIndex, targetStage, targetScorch, curKind, curOverlaySlot);
            }
            return;
        }

        // Gutted (GuttedShell / RuinedTower) -> Rubble (RubbleMound): migrate overlay slot.
        if (curKind != DamagedMeshKind.None && curOverlaySlot >= 0)
        {
            DamageOverlayLayer? oldLayer = batch.Overlays[(int)curKind];
            if (oldLayer is not null && curOverlaySlot < oldLayer.Count)
            {
                ReadBufferInstance(oldLayer.Buffer, curOverlaySlot * FloatsPerInstance,
                    out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
                    out Vector3 origin, out Color colour);
                SwapRemoveOverlayInstance(batch, curKind, curOverlaySlot);
                Transform3D overlayTransform = BuildDamagedTransform(
                    xAxis, yAxis, zAxis, origin, targetKind, flags.BreachVariant,
                    rec.Archetype, _destructionState!);
                int newSlot = AddOverlayInstance(
                    resident, batch, targetKind, overlayTransform, colour, scorchF,
                    isExtruded: false, itemIndex: recordIndex);
                index.SetRecordState(recordIndex, targetStage, targetScorch, targetKind, newSlot);
            }
        }
    }

    private void ApplyExtrudedDamage(
        Resident resident,
        CellGeometryBatch batch,
        StructureCellDamageIndex index,
        int extrudedIndex,
        BuildingDamageFlags flags)
    {
        ref readonly ResidentExtrudedSlice slice = ref index.GetExtrudedSlice(extrudedIndex);
        DamageStage targetStage = flags.Stage;
        float scorchF = StructureDestructionMapping.ScorchFactor(flags);
        byte targetScorch = StructureDestructionMapping.QuantizeScorch(scorchF);
        index.GetExtrudedState(extrudedIndex, out DamageStage curStage, out byte curScorch,
            out DamagedMeshKind curKind, out int curOverlaySlot);
        if (targetStage < curStage)
        {
            targetStage = curStage;
        }

        if (targetStage == curStage && targetScorch == curScorch)
        {
            return;
        }

        if (targetStage == DamageStage.Intact)
        {
            return;
        }

        if (targetStage == DamageStage.Light)
        {
            if (slice.VertexCount > 0 && slice.SurfaceIndex < batch.ExtrudedInstances.Length
                && batch.ExtrudedUv is not null && batch.ExtrudedUv2 is not null && batch.ExtrudedColors is not null)
            {
                int globalStart = slice.SurfaceIndex * MaxVerticesPerSurface + slice.LocalVertexStart;
                for (int i = 0; i < slice.VertexCount; i++)
                {
                    Vector2 uv2 = batch.ExtrudedUv2[globalStart + i];
                    batch.ExtrudedUv2[globalStart + i] = new Vector2(uv2.X, scorchF);
                }

                if (batch.ExtrudedInstances[slice.SurfaceIndex].Mesh is ArrayMesh extMesh)
                {
                    byte[] attr = RentBuffer(slice.VertexCount * _attributeStride);
                    EncodeAttributes(batch.ExtrudedUv, batch.ExtrudedUv2, batch.ExtrudedColors,
                        globalStart, slice.VertexCount, attr);
                    RenderingServer.MeshSurfaceUpdateAttributeRegion(
                        extMesh.GetRid(), 0, slice.LocalVertexStart * _attributeStride, attr);
                    ReturnBuffer(attr);
                }
            }

            index.SetExtrudedState(extrudedIndex, DamageStage.Light, targetScorch, DamagedMeshKind.None, -1);
            return;
        }

        if (curStage < DamageStage.Gutted && slice.VertexCount > 0
            && slice.SurfaceIndex < batch.ExtrudedInstances.Length)
        {
            if (batch.ExtrudedInstances[slice.SurfaceIndex].Mesh is ArrayMesh extMesh)
            {
                byte[] zeroVerts = RentBuffer(slice.VertexCount * _vertexStride);
                Array.Clear(zeroVerts, 0, zeroVerts.Length);
                RenderingServer.MeshSurfaceUpdateVertexRegion(
                    extMesh.GetRid(), 0, slice.LocalVertexStart * _vertexStride, zeroVerts);
                ReturnBuffer(zeroVerts);
            }
        }

        // Only the primary slice (Length > 0) owns the overlay instance for multi-surface meshes.
        if (slice.Length <= 0.0f)
        {
            index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, DamagedMeshKind.None, -1);
            return;
        }

        DamagedMeshKind targetKind = StructureDestructionMapping.SelectDamagedMeshKind(
            targetStage, slice.CanonicalId);

        if (curStage < DamageStage.Gutted)
        {
            Transform3D overlayTransform = BuildExtrudedDamagedTransform(
                slice.CentreEastOffset, slice.CentreNorthOffset, slice.BaseY, slice.BodyTop,
                slice.Length, slice.Width, slice.Yaw, targetKind, flags.BreachVariant,
                slice.Archetype, _destructionState!);
            Color colour = UnpackColor(slice.PackedColorRgba);
            int newSlot = AddOverlayInstance(
                resident, batch, targetKind, overlayTransform, colour, scorchF,
                isExtruded: true, itemIndex: extrudedIndex);
            index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, targetKind, newSlot);
            return;
        }

        if (curKind == targetKind && curOverlaySlot >= 0)
        {
            DamageOverlayLayer? layer = batch.Overlays[(int)curKind];
            if (layer is not null && curOverlaySlot < layer.Count)
            {
                int oo = curOverlaySlot * FloatsPerInstance;
                layer.Buffer[oo + 17] = scorchF;
                layer.MultiMesh.SetInstanceCustomData(curOverlaySlot, new Color(0.0f, scorchF, 0.0f, 0.0f));
                index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, curKind, curOverlaySlot);
            }
            return;
        }

        if (curKind != DamagedMeshKind.None && curOverlaySlot >= 0)
        {
            SwapRemoveOverlayInstance(batch, curKind, curOverlaySlot);
            Transform3D overlayTransform = BuildExtrudedDamagedTransform(
                slice.CentreEastOffset, slice.CentreNorthOffset, slice.BaseY, slice.BodyTop,
                slice.Length, slice.Width, slice.Yaw, targetKind, flags.BreachVariant,
                slice.Archetype, _destructionState!);
            Color colour = UnpackColor(slice.PackedColorRgba);
            int newSlot = AddOverlayInstance(
                resident, batch, targetKind, overlayTransform, colour, scorchF,
                isExtruded: true, itemIndex: extrudedIndex);
            index.SetExtrudedState(extrudedIndex, targetStage, targetScorch, targetKind, newSlot);
        }
    }

    private int AddOverlayInstance(
        Resident resident,
        CellGeometryBatch batch,
        DamagedMeshKind kind,
        Transform3D transform,
        Color colour,
        float scorch,
        bool isExtruded,
        int itemIndex)
    {
        DamageOverlayLayer? layer = batch.Overlays[(int)kind];
        if (layer is null)
        {
            const int initialCap = 16;
            Vector4 cellFade = CurrentBuildingFade(block: false);
            float cellRangeEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(
                EffectiveNearFadeEnd, (float)_cellSize, _currentAgl);
            batch.Fade = cellFade;
            batch.RangeEnd = cellRangeEnd;
            layer = CreateOverlayLayer(
                resident.Node, kind, initialCap, batch.Palette, cellFade, cellRangeEnd, resident.Shadows);
            resident.TrackedGeometries.Add(new TrackedGeometry(
                layer.Instance, VisibilityGroup.CellBuilding, (float)_cellSize, 0.0f,
                resident.Centre.X, resident.Centre.Y, (float)_cellSize * 0.70710678f,
                batch.Palette, OpaqueMaterialKind.None, isOpaque: false));
            batch.Overlays[(int)kind] = layer;
            resident.GeometryInstances++;
            ResidentGeometryInstances++;
            long bytes = (long)layer.Buffer.Length * sizeof(float);
            resident.Bytes += bytes;
        }

        int slot = layer.Count;
        if (slot >= layer.Capacity)
        {
            int newCap = layer.Capacity * 2;
            long oldBytes = (long)layer.Buffer.Length * sizeof(float);
            Array.Resize(ref layer.Buffer, newCap * FloatsPerInstance);
            Array.Resize(ref layer.Refs, newCap);
            layer.Capacity = newCap;
            resident.Bytes += (long)layer.Buffer.Length * sizeof(float) - oldBytes;

            WriteOverlayBufferSlot(layer.Buffer, slot, transform, colour, scorch);
            layer.Refs[slot] = new OverlayBackRef(isExtruded, itemIndex);
            layer.Count = slot + 1;

            layer.MultiMesh.InstanceCount = newCap;
            layer.MultiMesh.Buffer = layer.Buffer;
            layer.MultiMesh.VisibleInstanceCount = layer.Count;
        }
        else
        {
            WriteOverlayBufferSlot(layer.Buffer, slot, transform, colour, scorch);
            layer.Refs[slot] = new OverlayBackRef(isExtruded, itemIndex);
            layer.Count = slot + 1;
            layer.MultiMesh.SetInstanceTransform(slot, transform);
            layer.MultiMesh.SetInstanceColor(slot, colour);
            layer.MultiMesh.SetInstanceCustomData(slot, new Color(0.0f, scorch, 0.0f, 0.0f));
            layer.MultiMesh.VisibleInstanceCount = layer.Count;
        }

        resident.Instances++;
        ResidentInstances++;
        long tri = _damagedKitTriangles[(int)kind];
        resident.TrianglesInstanced += tri;
        ResidentTrianglesInstanced += tri;
        return slot;
    }

    private static void SwapRemoveOverlayInstance(
        CellGeometryBatch batch,
        DamagedMeshKind kind,
        int slot)
    {
        DamageOverlayLayer? layer = batch.Overlays[(int)kind];
        if (layer is null || slot < 0 || slot >= layer.Count)
        {
            return;
        }

        int last = layer.Count - 1;
        if (slot != last)
        {
            int srcOff = last * FloatsPerInstance;
            int dstOff = slot * FloatsPerInstance;
            Array.Copy(layer.Buffer, srcOff, layer.Buffer, dstOff, FloatsPerInstance);
            OverlayBackRef moved = layer.Refs[last];
            layer.Refs[slot] = moved;
            if (batch.DamageIndex is { } index)
            {
                if (moved.IsExtruded)
                {
                    index.SetExtrudedOverlaySlot(moved.Index, slot);
                }
                else
                {
                    index.SetRecordOverlaySlot(moved.Index, slot);
                }
            }

            ReadBufferInstance(layer.Buffer, dstOff, out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
                out Vector3 origin, out Color colour);
            var t = new Transform3D(new Basis(xAxis, yAxis, zAxis), origin);
            layer.MultiMesh.SetInstanceTransform(slot, t);
            layer.MultiMesh.SetInstanceColor(slot, colour);
            layer.MultiMesh.SetInstanceCustomData(slot, new Color(0.0f, layer.Buffer[dstOff + 17], 0.0f, 0.0f));
        }

        layer.Count = last;
        layer.MultiMesh.VisibleInstanceCount = last;
    }

    private DamageOverlayLayer CreateOverlayLayer(
        Node3D parent,
        DamagedMeshKind kind,
        int capacity,
        PaletteSet palette,
        Vector4 fade,
        float rangeEnd,
        bool shadows)
    {
        var mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            Mesh = _damagedKit[(int)kind],
            InstanceCount = capacity,
            VisibleInstanceCount = 0,
        };
        var buffer = new float[capacity * FloatsPerInstance];
        mm.Buffer = buffer;
        var instance = new MultiMeshInstance3D
        {
            Name = $"DamageOverlay_{kind}",
            Layers = VisualLayer,
            Multimesh = mm,
            MaterialOverride = palette.DamagedInstancedMaterial,
            CastShadow = shadows
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            VisibilityRangeEnd = rangeEnd,
            VisibilityRangeEndMargin = 200.0f,
        };
        instance.SetInstanceShaderParameter("fade", fade);
        parent.AddChild(instance);
        return new DamageOverlayLayer
        {
            MultiMesh = mm,
            Instance = instance,
            Buffer = buffer,
            Refs = new OverlayBackRef[capacity],
            Capacity = capacity,
            Count = 0,
        };
    }

    private static int NextOverlayCapacity(int count)
    {
        int cap = 16;
        while (cap < count)
        {
            cap *= 2;
        }
        return cap;
    }

    private static void WriteOverlayBufferSlot(
        float[] buffer, int slot, Transform3D transform, Color colour, float scorch)
    {
        int o = slot * FloatsPerInstance;
        Vector3 x = transform.Basis.X;
        Vector3 y = transform.Basis.Y;
        Vector3 z = transform.Basis.Z;
        Vector3 p = transform.Origin;
        buffer[o + 0] = x.X; buffer[o + 1] = y.X; buffer[o + 2] = z.X; buffer[o + 3] = p.X;
        buffer[o + 4] = x.Y; buffer[o + 5] = y.Y; buffer[o + 6] = z.Y; buffer[o + 7] = p.Y;
        buffer[o + 8] = x.Z; buffer[o + 9] = y.Z; buffer[o + 10] = z.Z; buffer[o + 11] = p.Z;
        buffer[o + 12] = colour.R; buffer[o + 13] = colour.G; buffer[o + 14] = colour.B; buffer[o + 15] = colour.A;
        buffer[o + 16] = 0.0f; buffer[o + 17] = scorch; buffer[o + 18] = 0.0f; buffer[o + 19] = 0.0f;
    }

    private static void ReadBufferInstance(
        float[] buffer, int offset,
        out Vector3 xAxis, out Vector3 yAxis, out Vector3 zAxis,
        out Vector3 origin, out Color colour)
    {
        xAxis = new Vector3(buffer[offset + 0], buffer[offset + 4], buffer[offset + 8]);
        yAxis = new Vector3(buffer[offset + 1], buffer[offset + 5], buffer[offset + 9]);
        zAxis = new Vector3(buffer[offset + 2], buffer[offset + 6], buffer[offset + 10]);
        origin = new Vector3(buffer[offset + 3], buffer[offset + 7], buffer[offset + 11]);
        colour = new Color(buffer[offset + 12], buffer[offset + 13], buffer[offset + 14], buffer[offset + 15]);
    }

    private static Transform3D BuildDamagedTransform(
        Vector3 xAxis, Vector3 yAxis, Vector3 zAxis, Vector3 origin,
        DamagedMeshKind kind, byte breachVariant, byte archetype, WorldDestructionState state)
    {
        if (kind == DamagedMeshKind.GuttedShell || kind == DamagedMeshKind.RubbleMound)
        {
            if ((breachVariant & 1) != 0) xAxis = -xAxis;
            if ((breachVariant & 2) != 0) zAxis = -zAxis;
        }

        if (kind == DamagedMeshKind.RubbleMound)
        {
            float intactH = MathF.Abs(yAxis.Y);
            float rubbleH = (float)state.GetRubbleHeightM(archetype);
            float h = MathF.Max(0.8f, MathF.Min(intactH, rubbleH + 0.4f));
            yAxis = new Vector3(0.0f, h, 0.0f);
        }

        return new Transform3D(new Basis(xAxis, yAxis, zAxis), origin);
    }

    private static Transform3D BuildExtrudedDamagedTransform(
        float ce, float cn, float baseY, float bodyTop, float len, float wid, float yaw,
        DamagedMeshKind kind, byte breachVariant, byte archetype, WorldDestructionState state)
    {
        float c = MathF.Cos(yaw), s = MathF.Sin(yaw);
        var xAxis = new Vector3(c, 0.0f, -s) * len;
        var yAxis = new Vector3(0.0f, bodyTop, 0.0f);
        var zAxis = new Vector3(s, 0.0f, c) * wid;
        var origin = new Vector3(ce, baseY, -cn);
        return BuildDamagedTransform(xAxis, yAxis, zAxis, origin, kind, breachVariant, archetype, state);
    }

    private static uint PackColor(Color c)
    {
        uint r = (uint)Math.Clamp(c.R * 255.0, 0.0, 255.0);
        uint g = (uint)Math.Clamp(c.G * 255.0, 0.0, 255.0);
        uint b = (uint)Math.Clamp(c.B * 255.0, 0.0, 255.0);
        uint a = (uint)Math.Clamp(c.A * 255.0, 0.0, 255.0);
        return r | (g << 8) | (b << 16) | (a << 24);
    }

    private static Color UnpackColor(uint packed) =>
        new((packed & 0xFF) / 255.0f, ((packed >> 8) & 0xFF) / 255.0f,
            ((packed >> 16) & 0xFF) / 255.0f, ((packed >> 24) & 0xFF) / 255.0f);

    /// <summary>
    /// Visual review helper invoked only when <c>--destruction-visual-proof</c> is passed:
    /// seeds Caen landmark damage states (procedural castle/church/abbey + authored GLB) and
    /// bombed Caen sector masks so L2 8 km blocks and pooled smoke render even from distant views.
    /// </summary>
    private void ApplyVisualProofLandmarksAndBlocks()
    {
        if (_destructionState is null)
        {
            return;
        }

        var lmEntries = new List<BuildingWireEntry>();
        for (int i = 0; i < _landmarks.Count; i++)
        {
            Landmark lm = _landmarks[i];
            BuildingDamageFlags? flags = lm.Id switch
            {
                "caen-castle" => new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 1),
                "eglise-saint-pierre-caen" => new BuildingDamageFlags(DamageStage.Rubble, FireState.Smouldering, 0),
                "abbaye-aux-dames" => new BuildingDamageFlags(DamageStage.Gutted, FireState.ActiveFire, 2),
                "abbaye-aux-hommes" => new BuildingDamageFlags(DamageStage.Light, FireState.Smouldering, 0),
                _ => null,
            };

            if (flags is { } f)
            {
                lmEntries.Add(new BuildingWireEntry(lm.Key, f));
            }
        }

        if (lmEntries.Count > 0)
        {
            _destructionState.ApplyWireLandmarks(1U, isFullSnapshot: true,
                System.Runtime.InteropServices.CollectionsMarshal.AsSpan(lmEntries));
        }

        // Seed bombed Caen L2 swath in cell (0, -3) and cell (0, -2) around castle/abbey
        // so distant L2 views (8-12 km away) show the 256x256 R8 mask before L0/L1 cells load.
        var mask03 = default(RazedSectorMask);
        for (int sy = 10; sy <= 15; sy++)
        {
            for (int sx = 4; sx <= 14; sx++)
            {
                mask03.Set(sx, sy);
            }
        }
        _destructionState.ApplyWireCellFull(0, -3, 1U, in mask03, ReadOnlySpan<BuildingWireEntry>.Empty);

        var mask02 = default(RazedSectorMask);
        for (int sy = 0; sy <= 4; sy++)
        {
            for (int sx = 3; sx <= 13; sx++)
            {
                mask02.Set(sx, sy);
            }
        }
        _destructionState.ApplyWireCellFull(0, -2, 1U, in mask02, ReadOnlySpan<BuildingWireEntry>.Empty);
    }

    /// <summary>
    /// Visual review helper invoked only when <c>--destruction-visual-proof</c> is passed:
    /// paints side-by-side Intact, Light, Gutted (including RuinedTower), and Rubble bands
    /// across downtown Caen cell (0, -3) using the real <see cref="WorldDestructionState"/>
    /// wire-apply path, plus active WWII fire/smoke clusters.
    /// </summary>
    private void ApplyVisualProofPattern(StructureCell.Data data, int cellX, int cellY)
    {
        if (_destructionState is null)
        {
            return;
        }

        var entries = new List<BuildingWireEntry>();
        var seen = new HashSet<ulong>();
        int fireClusterCount = 0;
        foreach (StructureCell.Record rec in data.Records)
        {
            if (rec.North < 1380.0f || rec.North > 1920.0f || rec.East < 980.0f || rec.East >= 1250.0f)
            {
                continue;
            }

            ulong id = StructureIdentity.CanonicalId(in rec);
            if (!seen.Add(id))
            {
                continue;
            }

            // Downtown Caen band around church tower (1064, 1658):
            //   east < 980            -> Intact (control)
            //   980 <= east < 1045    -> Light scorch
            //   1045 <= east < 1125   -> GuttedShell + RuinedTower
            //   1125 <= east < 1250   -> RubbleMound
            //   east >= 1250          -> 125 m RazedSectorMask
            DamageStage stage = rec.East < 1045.0f ? DamageStage.Light
                : rec.East < 1125.0f ? DamageStage.Gutted
                : DamageStage.Rubble;

            FireState fire = FireState.BurnedOut;
            if (stage == DamageStage.Gutted && rec.North >= 1500.0f && rec.North < 1625.0f && fireClusterCount < 7)
            {
                fire = FireState.ActiveFire;
                fireClusterCount++;
            }
            else if (stage == DamageStage.Gutted && (id & 15UL) == 3UL)
            {
                fire = FireState.ActiveFire;
            }
            else if (stage == DamageStage.Rubble && (id & 31UL) == 5UL)
            {
                fire = FireState.Smouldering;
            }

            if (entries.Count < WorldDestructionState.DefaultMaxTrackedPerCell)
            {
                entries.Add(new BuildingWireEntry(id,
                    new BuildingDamageFlags(stage, fire, (byte)(id & 3UL))));
            }
        }

        foreach (StructureCell.Mesh mesh in data.Meshes)
        {
            int pts = mesh.Points.Length / 2;
            if (pts == 0) continue;
            float ce = 0.0f, cn = 0.0f;
            for (int i = 0; i < pts; i++)
            {
                ce += mesh.Points[i * 2];
                cn += mesh.Points[i * 2 + 1];
            }
            ce /= pts;
            cn /= pts;
            if (cn < 1380.0f || cn > 1920.0f || ce < 980.0f || ce >= 1250.0f)
            {
                continue;
            }

            ulong id = StructureIdentity.CanonicalId(mesh);
            if (!seen.Add(id))
            {
                continue;
            }

            DamageStage stage = ce < 1045.0f ? DamageStage.Light
                : ce < 1125.0f ? DamageStage.Gutted
                : DamageStage.Rubble;
            FireState fire = stage == DamageStage.Gutted && (id & 7UL) == 1UL
                ? FireState.ActiveFire
                : FireState.BurnedOut;

            if (entries.Count < WorldDestructionState.DefaultMaxTrackedPerCell)
            {
                entries.Add(new BuildingWireEntry(id,
                    new BuildingDamageFlags(stage, fire, (byte)(id & 3UL))));
            }
        }

        var razedMask = default(RazedSectorMask);
        for (int sy = 12; sy <= 14; sy++)
        {
            for (int sx = 10; sx <= 13; sx++)
            {
                razedMask.Set(sx, sy);
            }
        }
        if (entries.Count > 0)
        {
            _destructionState.ApplyWireCellFull(cellX, cellY, 2U, in razedMask,
                System.Runtime.InteropServices.CollectionsMarshal.AsSpan(entries));
        }
    }

    // ------------------------------------------------------------------ palette

    private PaletteSet LoadPaletteSet(string name)
    {
        string path = $"res://assets/structures/palettes/{name}.json";
        if (!FileAccess.FileExists(path))
        {
            GD.PushWarning($"Structures palette {path} missing; using normandy");
            path = "res://assets/structures/palettes/normandy.json";
        }

        var palette = new PaletteSet { Name = name };
        palette.Data = JsonSerializer.Deserialize<Palette>(
            FileAccess.GetFileAsString(path), Options) ?? new Palette();
        int archetypes = StructureCell.Archetypes.Length;
        palette.WallIndex = new int[archetypes][];
        palette.RoofIndex = new int[archetypes][];
        palette.Style = new int[archetypes];
        for (int i = 0; i < archetypes; i++)
        {
            ArchetypePalette entry = palette.Data.Archetypes.TryGetValue(
                StructureCell.Archetypes[i], out ArchetypePalette? found)
                ? found : new ArchetypePalette();
            palette.WallIndex[i] = entry.Walls.Length > 0 ? entry.Walls : new[] { 0 };
            palette.RoofIndex[i] = entry.Roofs.Length > 0 ? entry.Roofs : new[] { 0 };
            palette.Style[i] = entry.Style;
        }

        return palette;
    }

    private void UpdateNightBlackout()
    {
        float blackout = SkyAtmosphereModel.ComputeBlackoutLightFactor(
            SkyAtmosphereModel.Current.SunElevationDegrees);
        if (MathF.Abs(blackout - _appliedNightBlackout) <= 1e-4f)
        {
            return;
        }

        _appliedNightBlackout = blackout;
        foreach (PaletteSet palette in _palettes.Values)
        {
            palette.InstancedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.InstancedMaterialOpaque?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.DamagedInstancedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BakedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BakedMaterialOpaque?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BlockMaterialOpaque?.SetShaderParameter(ParamNightBlackout, blackout);
            palette.BakedDoubleSidedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
        }

        foreach (Resident resident in _resident.Values)
        {
            if (resident.BlockBatches is not { } blockBatches)
            {
                continue;
            }

            for (int i = 0; i < blockBatches.Count; i++)
            {
                blockBatches[i].DamagedMaterial?.SetShaderParameter(ParamNightBlackout, blackout);
            }
        }
    }

    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.IsEffectivelyEqual(in binding))
        {
            return;
        }

        _volumetricCloudShadow = binding;
        _hasAppliedVolumetricCloudShadow = true;
        foreach (PaletteSet palette in _palettes.Values)
        {
            binding.ApplyTo(palette.InstancedMaterial);
            binding.ApplyTo(palette.InstancedMaterialOpaque);
            binding.ApplyTo(palette.DamagedInstancedMaterial);
            binding.ApplyTo(palette.BakedMaterial);
            binding.ApplyTo(palette.BakedMaterialOpaque);
            binding.ApplyTo(palette.BlockMaterialOpaque);
            binding.ApplyTo(palette.BakedDoubleSidedMaterial);
        }

        binding.ApplyTo(_networkMaterial);
        binding.ApplyTo(_networkBridgeOpaqueMaterial);
        binding.ApplyTo(_networkRoadMaterial);
        binding.ApplyTo(_networkRoadOpaqueMaterial);

        foreach (Resident resident in _resident.Values)
        {
            if (resident.BlockBatches is not { } blockBatches)
            {
                continue;
            }

            for (int i = 0; i < blockBatches.Count; i++)
            {
                binding.ApplyTo(blockBatches[i].DamagedMaterial);
            }
        }
    }

    private static ShaderMaterial NewMaterial(Shader shader, PaletteSet palette,
        bool instanced)
    {
        var material = new ShaderMaterial { Shader = shader };
        material.SetShaderParameter("instanced", instanced);
        material.SetShaderParameter("wall_colors", ColourTable(palette.Data.Walls));
        material.SetShaderParameter("roof_colors", ColourTable(palette.Data.Roofs));
        material.SetShaderParameter(
            ParamNightBlackout,
            SkyAtmosphereModel.ComputeBlackoutLightFactor(
                SkyAtmosphereModel.Current.SunElevationDegrees));
        return material;
    }

    private static Vector3[] ColourTable(float[][] source)
    {
        var table = new Vector3[16];
        for (int i = 0; i < table.Length; i++)
        {
            float[] c = i < source.Length && source[i].Length >= 3
                ? source[i] : new[] { 0.7f, 0.7f, 0.7f };
            table[i] = new Vector3(
                MathF.Pow(MathF.Max(c[0], 0.0f), 2.2f),
                MathF.Pow(MathF.Max(c[1], 0.0f), 2.2f),
                MathF.Pow(MathF.Max(c[2], 0.0f), 2.2f));
        }

        return table;
    }

    private static Color PaletteColour(PaletteSet palette, byte archetype, byte variant,
        ulong id)
    {
        int a = Math.Min((int)archetype, palette.WallIndex.Length - 1);
        int[] walls = palette.WallIndex[a], roofs = palette.RoofIndex[a];
        int wall = walls[variant % walls.Length];
        int roof = roofs[variant % roofs.Length];
        // Seed from the stable ID: per-building weathering and window variation.
        ulong mixed = (id ^ (id >> 29)) * 0xBF58476D1CE4E5B9UL;
        float seed = ((mixed >> 40) & 255) / 255.0f;
        return new Color(wall / 15.0f, roof / 15.0f, palette.Style[a] / 15.0f, seed);
    }

    private PaletteSet PaletteOf(Request request) => request.Palette ?? _defaultPalette;

    /// <summary>
    /// Guards the hand-written MultiMesh buffer layout against an engine change:
    /// writes one known transform and reads it back.
    /// </summary>
    private static void VerifyBufferLayout()
    {
        if (DisplayServer.GetName() == "headless")
        {
            return;   // the dummy renderer keeps no MultiMesh data to read back
        }

        var multiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = 1,
        };
        float[] buffer =
        {
            1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12,
            0.1f, 0.2f, 0.3f, 0.4f, 13, 0, 0, 0,
        };
        multiMesh.Buffer = buffer;
        Transform3D t = multiMesh.GetInstanceTransform(0);
        bool ok = Mathf.IsEqualApprox(t.Basis.X.X, 1) && Mathf.IsEqualApprox(t.Basis.Y.X, 2)
            && Mathf.IsEqualApprox(t.Basis.X.Y, 5) && Mathf.IsEqualApprox(t.Origin.X, 4)
            && Mathf.IsEqualApprox(t.Origin.Z, 12)
            && Mathf.IsEqualApprox(multiMesh.GetInstanceCustomData(0).R, 13);
        if (!ok)
        {
            GD.PushError($"Structures: unexpected MultiMesh buffer layout ({t}); "
                         + "buildings will render distorted");
        }
    }

    // ------------------------------------------------------------------ helpers

    private Vector4 CurrentBuildingFade(bool block) => block
        ? new Vector4(EffectiveNearFadeStart, EffectiveNearFadeEnd, EffectiveFarFadeStart, EffectiveFarFadeEnd)
        : new Vector4(-2.0f, -1.0f, EffectiveNearFadeStart, EffectiveNearFadeEnd);

    private Vector4 CurrentNetworkFade(bool block) => block
        ? new Vector4(-2.0f, -1.0f, EffectiveNetworkFarFadeStart, EffectiveFarFadeEnd)
        : new Vector4(-2.0f, -1.0f, EffectiveNetworkNearFadeStart, EffectiveNetworkNearFadeEnd);

    private bool TryGetCameraAgl(out float agl)
    {
        if (!IsInsideTree() || GetViewport()?.GetCamera3D() is not { } camera || _map is null)
        {
            agl = 0.0f;
            return false;
        }

        if (Globe is { } globe)
        {
            Vec3 grid = globe.GridPosition(camera.GlobalPosition);
            agl = MathF.Max(0.0f, (float)(grid.Z - _map.HeightAt(grid.X, grid.Y)));
            return true;
        }

        Vector3 local = ToLocal(camera.GlobalPosition);
        agl = MathF.Max(0.0f, local.Y - (float)_map.HeightAt(local.X, -local.Z));
        return true;
    }

    private void RefreshVisibilityRanges(bool updateFadeAndBegin)
    {
        float cellSize = (float)_cellSize;
        float blockSize = (float)_blockSize;
        float cellBuildingEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNearFadeEnd, cellSize, _currentAgl);
        float cellNetworkEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNetworkNearFadeEnd, cellSize, _currentAgl);
        float blockBuildingEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl);
        float blockNetworkEnd = StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl);
        Vector4 cellBuildingFade = CurrentBuildingFade(block: false);
        Vector4 cellNetworkFade = CurrentNetworkFade(block: false);
        Vector4 blockBuildingFade = CurrentBuildingFade(block: true);
        Vector4 blockNetworkFade = CurrentNetworkFade(block: true);

        foreach (Resident resident in _resident.Values)
        {
            ApplyVisibilityToGeometries(
                resident.TrackedGeometries,
                updateFadeAndBegin,
                _currentAgl,
                EffectiveNearFadeStart,
                EffectiveNearFadeEnd,
                EffectiveNetworkNearFadeEnd,
                EffectiveFarFadeEnd,
                cellSize,
                blockSize,
                cellBuildingEnd,
                cellNetworkEnd,
                blockBuildingEnd,
                blockNetworkEnd,
                cellBuildingFade,
                cellNetworkFade,
                blockBuildingFade,
                blockNetworkFade);

            if (resident.Batches is { } batches)
            {
                for (int i = 0; i < batches.Count; i++)
                {
                    batches[i].RangeEnd = cellBuildingEnd;
                    if (updateFadeAndBegin)
                    {
                        batches[i].Fade = cellBuildingFade;
                    }
                }
            }
        }

        UpdateOpaqueMaterials();
    }

    private void UpdateOpaqueMaterials()
    {
        if (!_enabled || double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            return;
        }

        foreach (Resident resident in _resident.Values)
        {
            UpdateOpaqueMaterialsForGeometries(
                resident.TrackedGeometries, resident, _focusEast, _focusNorth, _currentAgl);
        }
    }

    private void UpdateOpaqueMaterialsForGeometries(
        List<TrackedGeometry> geometries,
        Resident? resident,
        double camEast,
        double camNorth,
        float agl)
    {
        Span<TrackedGeometry> span = System.Runtime.InteropServices.CollectionsMarshal.AsSpan(geometries);
        for (int i = 0; i < span.Length; i++)
        {
            ref TrackedGeometry tg = ref span[i];
            if (tg.OpaqueKind == OpaqueMaterialKind.None || !GodotObject.IsInstanceValid(tg.Instance))
            {
                continue;
            }

            if (resident is { Kind: Kind.Block, BlockBatches: { } blockBatches }
                && (tg.OpaqueKind == OpaqueMaterialKind.Baked || tg.OpaqueKind == OpaqueMaterialKind.Block)
                && IsBlockInstanceMaskApplied(blockBatches, tg.Instance))
            {
                tg.OpaqueKind = OpaqueMaterialKind.None;
                continue;
            }

            bool wantOpaque = IsNodeStrictlyOpaque(
                tg.Group, tg.CenterEast, tg.CenterNorth, tg.OpaqueHalfDiagMeters, agl, camEast, camNorth);
            if (wantOpaque == tg.IsOpaque)
            {
                continue;
            }

            ShaderMaterial? target = ResolveMaterial(tg.Palette, tg.OpaqueKind, wantOpaque);
            if (target is not null)
            {
                tg.Instance.MaterialOverride = target;
                tg.IsOpaque = wantOpaque;
            }
        }
    }

    private static bool IsBlockInstanceMaskApplied(
        List<BlockGeometryBatch> blockBatches,
        GeometryInstance3D instance)
    {
        for (int b = 0; b < blockBatches.Count; b++)
        {
            BlockGeometryBatch batch = blockBatches[b];
            if (!batch.HasMaskApplied)
            {
                continue;
            }

            for (int m = 0; m < batch.BlockMeshInstances.Count; m++)
            {
                if (ReferenceEquals(batch.BlockMeshInstances[m], instance))
                {
                    return true;
                }
            }
        }

        return false;
    }

    private bool IsNodeStrictlyOpaque(
        VisibilityGroup group,
        double centerEast,
        double centerNorth,
        float halfDiagMeters,
        float agl)
    {
        if (double.IsNaN(_focusEast) || double.IsNaN(_focusNorth))
        {
            return false;
        }

        return IsNodeStrictlyOpaque(
            group, centerEast, centerNorth, halfDiagMeters, agl, _focusEast, _focusNorth);
    }

    private bool IsNodeStrictlyOpaque(
        VisibilityGroup group,
        double centerEast,
        double centerNorth,
        float halfDiagMeters,
        float agl,
        double camEast,
        double camNorth)
    {
        GetFadeBand(group, out double fadeInEnd, out double fadeOutStart);
        double de = camEast - centerEast;
        double dn = camNorth - centerNorth;
        double horizDist = Math.Sqrt(de * de + dn * dn);
        return StructureStreamingMath.IsStrictlyOpaque(
            horizDist, halfDiagMeters, agl, fadeInEnd, fadeOutStart);
    }

    private void GetFadeBand(VisibilityGroup group, out double fadeInEnd, out double fadeOutStart)
    {
        switch (group)
        {
            case VisibilityGroup.CellBuilding:
                fadeInEnd = -1.0;
                fadeOutStart = EffectiveNearFadeStart;
                break;
            case VisibilityGroup.CellNetwork:
                fadeInEnd = -1.0;
                fadeOutStart = EffectiveNetworkNearFadeStart;
                break;
            case VisibilityGroup.BlockBuilding:
                fadeInEnd = EffectiveNearFadeEnd;
                fadeOutStart = EffectiveFarFadeStart;
                break;
            case VisibilityGroup.BlockNetwork:
                fadeInEnd = -1.0;
                fadeOutStart = EffectiveNetworkFarFadeStart;
                break;
            default:
                fadeInEnd = 0.0;
                fadeOutStart = 0.0;
                break;
        }
    }

    private ShaderMaterial? ResolveMaterial(
        PaletteSet? palette,
        OpaqueMaterialKind kind,
        bool opaque) => kind switch
    {
        OpaqueMaterialKind.Instanced => opaque ? palette?.InstancedMaterialOpaque : palette?.InstancedMaterial,
        OpaqueMaterialKind.Baked => opaque ? palette?.BakedMaterialOpaque : palette?.BakedMaterial,
        OpaqueMaterialKind.Block => opaque ? palette?.BlockMaterialOpaque : palette?.BakedMaterial,
        OpaqueMaterialKind.NetworkRoad => opaque ? _networkRoadOpaqueMaterial : _networkRoadMaterial,
        OpaqueMaterialKind.NetworkBridge => opaque ? _networkBridgeOpaqueMaterial : _networkMaterial,
        _ => null,
    };

    private void ApplyVisibilityToGeometries(List<TrackedGeometry> geometries, bool updateFadeAndBegin)
    {
        float cellSize = (float)_cellSize;
        float blockSize = (float)_blockSize;
        ApplyVisibilityToGeometries(
            geometries,
            updateFadeAndBegin,
            _currentAgl,
            EffectiveNearFadeStart,
            EffectiveNearFadeEnd,
            EffectiveNetworkNearFadeEnd,
            EffectiveFarFadeEnd,
            cellSize,
            blockSize,
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNearFadeEnd, cellSize, _currentAgl),
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveNetworkNearFadeEnd, cellSize, _currentAgl),
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl),
            StructureStreamingMath.ComputeVisibilityRangeEnd(EffectiveFarFadeEnd, blockSize, _currentAgl),
            CurrentBuildingFade(block: false),
            CurrentNetworkFade(block: false),
            CurrentBuildingFade(block: true),
            CurrentNetworkFade(block: true));
    }

    private static void ApplyVisibilityToGeometries(
        List<TrackedGeometry> geometries,
        bool updateFadeAndBegin,
        float agl,
        float nearFadeStart,
        float nearFadeEnd,
        float networkNearFadeEnd,
        float farFadeEnd,
        float cellSize,
        float blockSize,
        float cellBuildingEnd,
        float cellNetworkEnd,
        float blockBuildingEnd,
        float blockNetworkEnd,
        Vector4 cellBuildingFade,
        Vector4 cellNetworkFade,
        Vector4 blockBuildingFade,
        Vector4 blockNetworkFade)
    {
        for (int i = 0; i < geometries.Count; i++)
        {
            TrackedGeometry tg = geometries[i];
            if (!GodotObject.IsInstanceValid(tg.Instance))
            {
                continue;
            }

            switch (tg.Group)
            {
                case VisibilityGroup.CellBuilding:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == cellSize
                        ? cellBuildingEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(nearFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.SetInstanceShaderParameter("fade", cellBuildingFade);
                    }
                    break;
                case VisibilityGroup.CellNetwork:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == cellSize
                        ? cellNetworkEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(networkNearFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.SetInstanceShaderParameter("fade", cellNetworkFade);
                    }
                    break;
                case VisibilityGroup.BlockBuilding:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == blockSize
                        ? blockBuildingEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(farFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.VisibilityRangeBegin = Math.Max(nearFadeStart - tg.BeginHalfDiagMeters, 0.0f);
                        tg.Instance.SetInstanceShaderParameter("fade", blockBuildingFade);
                    }
                    break;
                case VisibilityGroup.BlockNetwork:
                    tg.Instance.VisibilityRangeEnd = tg.RangeSizeMeters == blockSize
                        ? blockNetworkEnd
                        : StructureStreamingMath.ComputeVisibilityRangeEnd(farFadeEnd, tg.RangeSizeMeters, agl);
                    if (updateFadeAndBegin)
                    {
                        tg.Instance.SetInstanceShaderParameter("fade", blockNetworkFade);
                    }
                    break;
            }
        }
    }

    private double RectDistance(int x, int y, double size)
    {
        double minE = x * size, minN = y * size;
        double dx = Math.Max(Math.Max(minE - _focusEast, 0.0), _focusEast - (minE + size));
        double dy = Math.Max(Math.Max(minN - _focusNorth, 0.0), _focusNorth - (minN + size));
        return Math.Sqrt(dx * dx + dy * dy);
    }

    // Key layout: bit 0 = kind, bits 1..32 = y, bits 33..62 = x (both offset so
    // they stay positive for any theatre-sized index).
    private const long KeyOffset = 0x10000000;

    private static long Key(Kind kind, int x, int y) =>
        ((x + KeyOffset) << 33) | ((y + KeyOffset) << 1) | (long)kind;

    private static (int X, int Y) Unkey(long key) =>
        ((int)((key >> 33) - KeyOffset), (int)(((key >> 1) & 0xFFFFFFFFL) - KeyOffset));

    private static double Elapsed(long start) =>
        (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency;
}
