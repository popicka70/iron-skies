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
    private const double BudgetMilliseconds = 1.0;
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
    private const int MinBlockQuadrantVertices = 16_384;
    private const int MaxPooledScratchLists = 16;
    private const int MaxPooledNetMeshes = 24;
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
    private byte[]? _zeroVertexBytes;
    private byte[]? _zeroAttributeBytes;
    private long _pooledBufferBytes;

    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNameCaseInsensitive = true,
    };

    private CompactStructureCatalog _cellCatalog = CompactStructureCatalog.Empty;
    private CompactStructureCatalog _blockCatalog = CompactStructureCatalog.Empty;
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
    private TerrainGroundMaskCache? _groundMaskCache;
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
    public bool Build(
        ITerrainSource map,
        string[]? allowedRegionIds = null,
        HashSet<string>? excludedRegionIds = null)
    {
        _map = map;
        _blockMap = CreateBlockHeightSource(map);
        _waterways = (map as CarvedTerrain)?.Waterways;
        StructureWorldBounds? bounds = map.HalfExtent < 1_000_000.0
            ? new StructureWorldBounds(
                map.Meta.Origin.Easting - map.HalfExtent - 48_000.0,
                map.Meta.Origin.Northing - map.HalfExtent - 48_000.0,
                map.Meta.Origin.Easting + map.HalfExtent + 48_000.0,
                map.Meta.Origin.Northing + map.HalfExtent + 48_000.0)
            : null;
        HashSet<string>? allowedSet = allowedRegionIds is { Length: > 0 }
            ? new HashSet<string>(allowedRegionIds, StringComparer.OrdinalIgnoreCase)
            : null;
        List<Bundle> bundles = OrderBundles(DiscoverBundles(bounds, allowedSet, excludedRegionIds));
        // Hand the ordered directories to the obstacle bootstrap that runs next, so it does
        // not parse every region manifest a second time (~0.1-0.5 s per region).
        _orderedDirectoriesHandoff = bundles.ConvertAll(bundle => bundle.Directory);
        if (bundles.Count == 0)
        {
            GD.Print("Structures: no bundle for this theatre");
            return false;
        }

        _cellSize = bundles[0].Manifest.CellSizeMeters;
        _groundMaskCache?.SetCellSize(_cellSize);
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
        var furnitureShader = GD.Load<Shader>("res://assets/shaders/structure_furniture.gdshader");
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
        foreach (ShaderMaterial network in new[]
                 { _networkMaterial, _networkBridgeOpaqueMaterial, _networkRoadMaterial, _networkRoadOpaqueMaterial })
        {
            WorldDrawOrder.Set(network, WorldDrawOrder.Network);
        }

        ApplyNetworkTextures(_networkMaterial);
        ApplyNetworkTextures(_networkBridgeOpaqueMaterial);
        ApplyNetworkTextures(_networkRoadMaterial);
        ApplyNetworkTextures(_networkRoadOpaqueMaterial);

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
                palette.FurnitureMaterial = NewMaterial(furnitureShader, palette, instanced: true);
                palette.BakedMaterial = NewMaterial(instancedShader, palette, instanced: false);
                palette.BakedMaterialOpaque = NewMaterial(cullBackOpaqueShader, palette, instanced: false);
                palette.BlockMaterialOpaque = NewMaterial(blockOpaqueShader, palette, instanced: false, applyTextures: false);
                palette.BakedDoubleSidedMaterial = NewMaterial(shader, palette, instanced: false);
                WorldDrawOrder.Set(palette.InstancedMaterialOpaque, WorldDrawOrder.Building);
                WorldDrawOrder.Set(palette.BakedMaterialOpaque, WorldDrawOrder.Building);
                WorldDrawOrder.Set(palette.InstancedMaterial, WorldDrawOrder.BuildingFading);
                WorldDrawOrder.Set(palette.DamagedInstancedMaterial, WorldDrawOrder.BuildingFading);
                WorldDrawOrder.Set(palette.FurnitureMaterial, WorldDrawOrder.Building);
                WorldDrawOrder.Set(palette.BakedMaterial, WorldDrawOrder.BuildingFading);
                WorldDrawOrder.Set(palette.BakedDoubleSidedMaterial, WorldDrawOrder.BuildingFading);
                WorldDrawOrder.Set(palette.BlockMaterialOpaque, WorldDrawOrder.BuildingBlock);
                if (lodDebug)
                {
                    palette.InstancedMaterial.SetShaderParameter("lod_debug", true);
                    palette.InstancedMaterialOpaque.SetShaderParameter("lod_debug", true);
                    palette.DamagedInstancedMaterial.SetShaderParameter("lod_debug", true);
                    palette.FurnitureMaterial.SetShaderParameter("lod_debug", true);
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
        // Cell catalog uses StructureObstacleField.MakeKey(x, y) so it is shared directly with
        // StructureObstacleField without a second 1.08M-entry sort (ADR-0044).
        int estCells = 0, estBlocks = 0;
        for (int i = 0; i < _regions.Length; i++)
        {
            estCells += _regions[i].Manifest.Cells.Count;
            estBlocks += _regions[i].Manifest.Blocks.Count;
        }
        var cellBuilder = new CompactStructureCatalog.Builder(isBlock: false, capacity: estCells);
        var blockBuilder = new CompactStructureCatalog.Builder(isBlock: true, capacity: estBlocks);
        var preloadedObstacleRegions = new List<StructureObstacleField.PreloadedRegion>(_regions.Length);
        for (int regionIndex = 0; regionIndex < _regions.Length; regionIndex++)
        {
            Region region = _regions[regionIndex];
            preloadedObstacleRegions.Add(new StructureObstacleField.PreloadedRegion
            {
                Id = region.Id,
                Directory = region.Directory,
                CellSizeMeters = region.Manifest.CellSizeMeters,
                Registry = region.Manifest.Registry,
                Era = region.Manifest.Era,
                Year = region.Manifest.Year,
                Sources = region.Manifest.Sources,
            });
            foreach (Entry entry in region.Manifest.Cells)
            {
                cellBuilder.Add(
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
        _preloadedObstacleRegions = preloadedObstacleRegions;
        _cellCatalog.ForEachSharedKey((_, entries) => WarnConflictingSharedKey(_regions, entries, "cell"));
        _blockCatalog.ForEachSharedKey((_, entries) => WarnConflictingSharedKey(_regions, entries, "block"));

        LoadingScreen.Step(LocalizationService.Tr("loading.step.structures_landmarks"));
        _landmarkData = LandmarkPrecinctData.Load();
        foreach (Region region in regions)
        {
            LoadLandmarks(region.Directory, _landmarkData, _landmarkKeys, Precincts, _landmarks,
                region.Palette, _landmarkExistsCache);
        }
        if (Precincts.Count > 0)
            GD.Print($"Structures: {Precincts.Count} authored visual precinct(s)");

        LoadingScreen.Step(LocalizationService.Tr("loading.step.structures_kit"));
        _kit = StructureKit.BuildAll();
        _kitTriangles = new int[_kit.Length];
        for (int i = 0; i < _kit.Length; i++)
        {
            _kitTriangles[i] = StructureKit.TriangleCount(_kit[i]);
        }

        InitNearDetailKits();

        _damagedKit = StructureKit.BuildDamagedAll();
        _damagedKitTriangles = new int[_damagedKit.Length];
        for (int i = 1; i < _damagedKit.Length; i++)
        {
            _damagedKitTriangles[i] = StructureKit.TriangleCount(_damagedKit[i]);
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
        LoadingScreen.Step(LocalizationService.Tr("loading.step.structures_warmup"));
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
        _furnitureListPool.Clear();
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
            _nearDetailPending = true;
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
    public void SetFocus(double east, double north, bool immediate = false,
        double immediateBlockRadius = double.PositiveInfinity)
    {
        if (!_enabled || !ToZoneFocus(east, north, out east, out north))
        {
            return;
        }

        double dx = east - _focusEast, dy = north - _focusNorth;
        if (!immediate && dx * dx + dy * dy < RefocusDistance * RefocusDistance)
        {
            return;
        }

        ApplyFocus(east, north, immediate, immediateBlockRadius);
    }

    private void ApplyFocus(double east, double north, bool immediate,
        double immediateBlockRadius = double.PositiveInfinity)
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
        List<(Request Request, long Key)>? immediateBatch = immediate
            ? new List<(Request Request, long Key)>(_wantedScratch.Count)
            : null;
        foreach ((double distance, Request request, long key) in _wantedScratch)
        {
            if (immediate && (request.Kind == Kind.Cell || distance <= immediateBlockRadius))
            {
                immediateBatch!.Add((request, key));
                continue;
            }

            _requested.TryGetValue(key, out int pending);
            _requested[key] = pending + 1;
            _requests.Add(request);
        }

        if (immediateBatch is { Count: > 0 })
        {
            BuildImmediateParallel(immediateBatch);
        }

        UpdateShadows();
        if (immediate)
        {
            UpdateNearDetail(immediate: true);
        }
        else
        {
            _nearDetailPending = true;
        }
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
        using PerfTrace.MainSpan span = PerfTrace.Span("structures");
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
        if (_nearDetailPending && Elapsed(start) < budget)
        {
            if (StepNearDetail())
            {
                worked = true;
            }
        }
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

        ProcessSegmentedDestructionUpdates();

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

}
