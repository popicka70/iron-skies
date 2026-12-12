using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Chunked, distance-based LOD terrain over a square theatre of any size.
///
/// Near chunks are 1 km tiles re-meshed as the camera moves. Beyond them, a
/// camera-centred <see cref="FarTerrainLod"/> reaches the altitude-dependent horizon
/// from the same height source, so mountains stay where the map puts them instead of
/// being flattened by a continental base mesh. Chunk meshes are lifted a few
/// centimetres above the far field to avoid z-fighting.
///
/// Extents come from the loaded heightmap metadata, so the same code serves the 40 km
/// Normandy sample and the 400 km regional bundle. The ortho and landcover textures are
/// currently global for the whole theatre; a virtual-texture page table comes next.
/// </summary>
public sealed partial class TerrainWorld : Node3D
{
    private const int ChunkSizeMeters = 1_000;
    /// <summary>Visual layer bit reserved for ground-only decals (e.g. airfield blast-pen gravel pads).</summary>
    public const uint TerrainDecalLayer = 1u << 1;
    private const int NearRadiusMeters = 10_000;
    private const float NearCutoutMeters = 7_500.0f;
    private const double DetailInvalidateRadiusMeters = 20_000.0;
    private const int MinBaseStepMeters = 200;
    private const int MaxBaseQuads = 200;
    private const float ChunkLiftMeters = 0.35f;
    public const double DefaultViewRangeMeters = 100_000.0;
    private const int BuildsPerUpdate = 8;
    private const int MaxChunkEvictionsPerFrame = 4;
    private const int MaxInFlightChunks = 6;
    private const double ChunkApplyBudgetMilliseconds = 2.5;
    private const double HitchThresholdSeconds = 0.05;
    private const double SlowFocusUpdateMilliseconds = 16.0;

    private sealed class Chunk
    {
        public required MeshInstance3D Node { get; init; }
        public int Lod { get; set; } = -1;
    }

    private sealed class Inset
    {
        public required TerrainLayer Layer { get; set; }
        public required Texture2D Texture { get; init; }
    }

    private readonly Dictionary<Vector2I, Chunk> _chunks = new();
    private readonly Dictionary<Vector2I, int> _desired = new(512);
    private readonly List<Vector2I> _pendingChunks = new(512);
    private readonly Queue<Vector2I> _pendingRemovals = new(64);
    private readonly HashSet<Vector2I> _pendingRemovalsSet = new();
    private readonly Stack<MeshInstance3D> _chunkNodePool = new(64);
    private readonly List<Inset> _insets = new();
    private readonly Dictionary<string, Inset> _insetCache = new();
    private readonly Dictionary<string, (TerrainLayer Layer, Task<Image?> Task)> _pendingInsets = new();
    private readonly BlockingCollection<ChunkJob> _chunkWork = new();
    private readonly ConcurrentQueue<BuiltChunkResult> _chunkResults = new();
    private readonly HashSet<Vector2I> _inFlightChunks = new();
    private readonly ConcurrentBag<ChunkBufferSet>[] _chunkBufferPools = CreateChunkBufferPools();
    private readonly ChunkBuildScratch _workerScratch = new();
    private readonly CancellationTokenSource _insetPrefetchStop = new();
    [ThreadStatic] private static ChunkBuildScratch? t_threadScratch;
    private Thread? _chunkWorker;
    private volatile bool _chunkStopping;
    private long _chunkGeneration;

    private const int ChunkPoolLods = 4;
    private const int MaxPooledChunkBuffersPerLod = 32;

    private static ConcurrentBag<ChunkBufferSet>[] CreateChunkBufferPools()
    {
        var pools = new ConcurrentBag<ChunkBufferSet>[ChunkPoolLods];
        for (int i = 0; i < pools.Length; i++)
            pools[i] = new ConcurrentBag<ChunkBufferSet>();
        return pools;
    }

    private static ChunkBuildScratch GetThreadScratch() => t_threadScratch ??= new ChunkBuildScratch();

    private ITerrainSource _map = null!;
    private ShaderMaterial _material = null!;
    private ShaderMaterial _lowlandMaterial = null!;
    private MeshInstance3D? _baseNode;
    private FarTerrainLod? _farTerrain;
    internal GlobeRender? Globe { get; set; }
    internal GeodeticTerrain? GeographicTerrain { get; init; }
    internal GeodeticTerrain? GeographicCollision { get; init; }
    private GeodeticImagery? _geodeticImagery;
    private bool _legacyFar;
    private int _lodDebug;
    private double _outerViewMeters = DefaultViewRangeMeters;
    private MountainPatchManager? _patchManager;
    private RenderOrigin? _renderOrigin;
    private WaterMask? _waterMask;
    private Texture2D? _waterMaskTexture;
    private Texture2D? _orthoTexture;
    private static readonly StringName ParamMoonDirection = new("moon_direction");
    private static readonly StringName ParamMoonIllumination = new("moon_illumination");
    private static readonly StringName ParamMoonColor = new("moon_color");
    private static readonly StringName ParamMoonGlintGain = new("moon_glint_gain");
    private static readonly StringName ParamRainDimpleStrength = new("rain_dimple_strength");
    private static readonly StringName ParamStormDarkening = new("storm_darkening");
    private static readonly StringName ParamLightningWaterFlash = new("lightning_water_flash");
    private static readonly StringName ParamRainRippleTime = new("rain_ripple_time");
    private static readonly StringName ParamCloudShadowStrength = new("cloud_shadow_strength");
    private static readonly StringName ParamCloudShadowCoverage = new("cloud_shadow_coverage");
    private static readonly StringName ParamCloudShadowSoftness = new("cloud_shadow_softness");
    private static readonly StringName ParamCloudShadowOffset = new("cloud_shadow_offset");
    private static readonly StringName ParamSunDirection = new("sun_direction");
    private static readonly StringName ParamSunColor = new("sun_color");
    private static readonly StringName ParamSunEnergy = new("sun_energy");
    private static readonly StringName ParamSkyTop = new("sky_top");
    private static readonly StringName ParamSkyHorizon = new("sky_horizon");
    private static readonly StringName ParamSkySolarHorizon = new("sky_solar_horizon");
    private static readonly StringName ParamSkyAntiSolarHorizon = new("sky_antisolar_horizon");
    private static readonly StringName ParamFogLightColor = new("fog_light_color");
    private static readonly StringName ParamLowSunWeight = new("low_sun_weight");
    private static readonly StringName ParamOvercastWeight = new("overcast_weight");
    private static readonly StringName ParamGlobeOuterM = new("globe_outer_m");
    private static readonly StringName ParamFogBegin = new("fog_begin");
    private static readonly StringName ParamFogEnd = new("fog_end");
    private static readonly StringName ParamFogCurve = new("fog_curve");
    private static readonly StringName ParamFogDensity = new("fog_density");
    private static readonly StringName ParamFogSkyAffect = new("fog_sky_affect");
    private static readonly StringName ParamFogAerialPerspective = new("fog_aerial_perspective");
    private static readonly StringName ParamCloudVolEnabled = new("cloud_vol_enabled");
    private static readonly StringName ParamCloudVolTex = new("cloud_vol_tex");
    private static readonly StringName ParamLodDebug = new("lod_debug");
    private static readonly StringName ParamWindDir = new("wind_dir");
    private static readonly StringName ParamWindSpeed = new("wind_speed");
    private static readonly StringName ParamTerrainFocus = new("terrain_focus");
    private static readonly StringName ParamRiverRenderOrigin = new("river_render_origin");
    private static readonly Color DefaultMoonWaterColor = new(0.84f, 0.90f, 1.00f);

    private bool _hasAppliedSkyAndSun;

    private bool _waterWeatherWasInactive = true;
    private int _lastWaterAtmoRevision = -1;
    private double _lastWaterWindSpeed = double.NaN;
    private WaterWeatherAndNightModel.WaterWeatherNightSample _lastWaterSample;

    private bool _cloudShadowsWereInactive = true;
    private CloudShadowModel.CloudShadowParams _lastCloudShadowParams;
    private float _cloudShadowCoverage;
    private float _cloudShadowSunElevDeg;
    private Vector3 _cloudShadowSunDir;
    private float _cloudShadowWindSpeedMs;
    private float _cloudShadowWindDirDeg;
    private float _cloudShadowBaseM;
    private double _cloudShadowElapsedSec;
    private bool _hasCloudShadowInput;

    private MeshInstance3D? _seaNode;
    private ShaderMaterial? _seaMaterial;
    private Texture2D? _volumetricCloudTex;
    private bool _volumetricCloudActive;
    private VolumetricCloudShadowBinding _volumetricCloudShadow;
    private bool _hasAppliedVolumetricCloudShadow;
    private ShaderMaterial? _riverMaterial;
    private CarvedTerrain? _profiledTerrain;
    private WaterwayData? _waterwayData;
    private WaterwayStreamer? _waterways;
    private FarWaterMask? _farWater;
    private Vector3 _sunDirection = new(-0.426f, 0.669f, 0.609f);
    private Color _sunColour = new(1.0f, 0.94f, 0.82f);
    private float _sunEnergy = 1.4f;
    private Color _skyTop = new(0.15f, 0.32f, 0.62f);
    private Color _skyHorizon = new(0.68f, 0.76f, 0.84f);
    private Color _skySolarHorizon = new(0.68f, 0.76f, 0.84f);
    private Color _skyAntiSolarHorizon = new(0.68f, 0.76f, 0.84f);
    private Color _fogLightColor = new(0.65f, 0.72f, 0.80f);
    private float _fogSkyAffect = 0.30f;
    private float _fogAerialPerspective = 0.65f;
    private float _fogBegin = (float)(DefaultViewRangeMeters * 0.55);
    private float _fogEnd = (float)DefaultViewRangeMeters;
    private float _fogCurve = 2.0f;
    private float _fogDensity = 1.0f;
    private float _lowSunWeight;
    private float _overcastWeight;
    private double _windSpeedMs = 2.5;
    private double _windFromDegrees = 225.0;
    private (ImageTexture Texture, Vector4 Rect)? _inlandMask;
    private ForestCanopyRect? _canopyEastRect;
    private string _textureDirectory = "";
    private Vector3 _focus;
    private double _lastNearCenterEast = double.NaN;
    private double _lastNearCenterNorth = double.NaN;
    private double _updateTimer;
    private int _nextPendingChunk;
    private bool _ready;
    private int _mapSizeMeters = 40_000;
    private double _mapHalfMeters = 20_000.0;
    private int _chunksPerAxis = 40;
    private int _baseStepMeters = 200;
    private string _insetKey = "";
    private long _startedTimestamp;
    private int _hitchCount;
    private double _worstFrameMs;
    private double _worstFocusUpdateMs;

    /// <summary>False when <c>--no-forests</c> asks for the pre-spec-0017 view.</summary>
    public bool EnableForestCanopy { get; set; } = true;

    /// <summary>False when <c>--no-ground-detail</c> asks for the legacy value-noise ground detail.</summary>
    public bool EnableGroundDetail { get; set; } = true;

    /// <summary>False when <c>--no-rock-shader</c> uses the lowland shader on all terrain chunks and rings.</summary>
    public bool EnableRockShader { get; set; } = true;

    private static readonly string[] GroundDetailSliceNames =
    [
        "0_temperate_pasture",
        "1_arable_furrows",
        "2_bocage_verge",
        "3_forest_floor_temperate",
        "4_alpine_meadow_scree",
        "5_mediterranean_dry",
        "6_coastal_dune_marsh",
        "7_rural_soil_track",
    ];
    private static Texture2DArray? _cachedGroundDetailAlbedo;
    private static Texture2DArray? _cachedGroundDetailNormal;
    private static bool _groundDetailLoadAttempted;

    internal ShaderMaterial? ForestCanopyMaterial =>
        EnableForestCanopy && DisplayServer.GetName() != "headless" ? _material : null;

    internal ShaderMaterial? ForestCanopyLowlandMaterial =>
        EnableForestCanopy && DisplayServer.GetName() != "headless" ? _lowlandMaterial : null;

    private void SetTerrainParameter(StringName name, Variant value)
    {
        _material?.SetShaderParameter(name, value);
        _lowlandMaterial?.SetShaderParameter(name, value);
    }

    public void Build(
        ITerrainSource map, string textureDirectory,
        MountainPatchManager? patchManager = null, WaterMask? waterMask = null,
        bool legacyFar = false)
    {
        _map = map;
        _textureDirectory = textureDirectory.TrimEnd('/');
        _patchManager = patchManager;
        _waterMask = waterMask;
        _legacyFar = legacyFar;
        string[] args = OS.GetCmdlineUserArgs();
        _lodDebug = Array.IndexOf(args, "--lod-debug-rock") >= 0 ? 5
            : Array.IndexOf(args, "--lod-debug-ortho") >= 0 ? 2
            : Array.IndexOf(args, "--lod-debug-canopy") >= 0 ? 3
            : Array.IndexOf(args, "--lod-debug-photo") >= 0 ? 4
            : Array.IndexOf(args, "--lod-debug") >= 0 ? 1 : 0;
        _waterMaskTexture = waterMask is null
            ? null : WaterMaskLoader.CreateTexture(waterMask);
        if (map is CarvedTerrain carved && carved.Waterways is { } waterways)
        {
            _profiledTerrain = carved;
            _inlandMask = waterways.CreateInlandMask();
            _waterwayData = waterways;
            _waterways = new WaterwayStreamer { Name = "Waterways", Globe = Globe };
            AddChild(_waterways);
        }
        _mapSizeMeters = (int)Math.Round(2.0 * map.HalfExtent);
        _mapHalfMeters = map.HalfExtent;
        _chunksPerAxis = Math.Max(1, (int)Math.Ceiling(
            _mapSizeMeters / (double)ChunkSizeMeters));
        // Keep the far-field mesh at roughly 200 × 200 quads regardless of map size.
        _baseStepMeters = Math.Max(
            MinBaseStepMeters, (_mapSizeMeters + MaxBaseQuads - 1) / MaxBaseQuads);
        (_material, _lowlandMaterial) = CreateMaterials(map, _textureDirectory);
        if (GeographicTerrain is { } geographic && DisplayServer.GetName() != "headless")
            _geodeticImagery = new GeodeticImagery(geographic, _material, _lowlandMaterial);
        if (_waterways is not null && _waterwayData is not null)
        {
            _riverMaterial = CreateWaterMaterial();
            UpdateWaterNightAndWeather(force: true);
            bool useMask = !_legacyFar && DisplayServer.GetName() != "headless";
            if (useMask)
            {
                _farWater = new FarWaterMask { Name = "FarWaterMask" };
                AddChild(_farWater);
                _farWater.Build(_waterwayData, _material, _lowlandMaterial);
                if (_renderOrigin is { } origin)
                    _farWater.SetRenderOrigin(origin);
            }
            _waterways.Build(_waterwayData, _riverMaterial, useMask);
        }
        ConfigureInsets();
        GD.Print($"Terrain: {_mapSizeMeters / 1000} km, {_chunksPerAxis}×{_chunksPerAxis} "
                 + $"chunks, "
                 + (_legacyFar
                     ? $"base step {_baseStepMeters} m"
                     : $"camera-centred far LOD to {_outerViewMeters / 1000.0:0} km")
                 + $", {_insets.Count} inset(s)");

        if (_legacyFar)
        {
            _baseNode = new MeshInstance3D
            {
                Name = "TerrainBase",
                Mesh = BuildGridMesh(
                    -_mapHalfMeters, -_mapHalfMeters, _mapSizeMeters, _baseStepMeters),
                MaterialOverride = _material,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                // Diagnostic legacy mode: the coarse far-field mesh is kept safely
                // below the fine chunks, as it was before spec 0015.
                Position = new Vector3(
                    0.0f, _mapSizeMeters > 100_000 ? -50.0f : -20.0f, 0.0f),
            };
            _baseNode.SetInstanceShaderParameter("near_cutout", NearCutoutMeters);
            if (_lodDebug == 1)
                _baseNode.SetInstanceShaderParameter("lod_tint", new Vector3(0.9f, 0.1f, 0.6f));
            AddChild(_baseNode);
        }
        else
        {
            _farTerrain = new FarTerrainLod
            {
                Name = "FarTerrainLod", Globe = Globe,
                GeographicHeightByRing = GeographicTerrain is null ? null : GeographicFarRingHeightAt,
            };
            AddChild(_farTerrain);
            _farTerrain.Build(_material, _mapHalfMeters, FarMeshHeightAt, _lowlandMaterial);
            if (_lodDebug == 1)
                _farTerrain.SetLodTint();
            _farTerrain.SetOuterRadius(_outerViewMeters);
        }

        AddWaterPlane();
        if (Globe is not null && _farTerrain is not null)
            _farTerrain.GlobeSea = _seaNode;
        _startedTimestamp = Stopwatch.GetTimestamp();
        _chunkWorker = new Thread(ChunkWorkerLoop)
        {
            IsBackground = true,
            Name = "TerrainChunkWorker",
        };
        _chunkWorker.Start();
        _ready = true;
    }

    /// <summary>Measured main-thread frame stalls (&gt; 50 ms) since the last reset.</summary>
    public int HitchCount => _hitchCount;
    public double WorstFrameMilliseconds => _worstFrameMs;
    public double WorstFocusUpdateMilliseconds => _worstFocusUpdateMs;

    public override void _ExitTree()
    {
        _insetPrefetchStop.Cancel();
        _chunkStopping = true;
        _chunkWork.CompleteAdding();
        _chunkWorker?.Join();
        _chunkWorker = null;
        _chunkWork.Dispose();
        while (_chunkResults.TryDequeue(out BuiltChunkResult? leftover))
            ReturnChunkBuffers(leftover.Data);
        for (int i = 0; i < _chunkBufferPools.Length; i++)
            _chunkBufferPools[i].Clear();
        _pendingRemovals.Clear();
        _pendingRemovalsSet.Clear();
        while (_chunkNodePool.Count > 0)
        {
            MeshInstance3D pooled = _chunkNodePool.Pop();
            if (GodotObject.IsInstanceValid(pooled))
            {
                pooled.GetParent()?.RemoveChild(pooled);
                pooled.QueueFree();
            }
        }
        _farTerrain?.Shutdown();
        _farTerrain = null;
        if (GeographicTerrain is { } geographic)
            GD.Print($"[geodetic] final: {geographic.Residency}; {_geodeticImagery?.Residency}");
        if (GeographicCollision is { } collision)
            GD.Print($"[geodetic] collision: {collision.Residency}");
        _geodeticImagery?.Dispose();
        _patchManager?.Dispose();
        _patchManager = null;
    }

    private readonly record struct ChunkJob(Vector2I Key, int Lod, long Generation);

    private sealed class BuiltChunkResult
    {
        public required BuiltChunkData Data { get; init; }
        public required long Generation { get; init; }
    }

    private sealed class ChunkBufferSet
    {
        public int PoolLod { get; init; } = -1;
        public required int VertexCount { get; init; }
        public required int IndexCount { get; init; }
        public required Vector3[] Vertices { get; init; }
        public required Vector3[] Normals { get; init; }
        public required int[] Indices { get; init; }
        public float[]? Custom0 { get; init; }
        public float[]? Custom1 { get; init; }
        public Vector2[]? Uv { get; init; }
        public Vector2[]? GeographicUv { get; init; }
    }

    private sealed class ChunkBuildScratch
    {
        public readonly List<Vector3> Vertices = new(2048);
        public readonly List<Vector3> Normals = new(2048);
        public readonly List<float> Custom0 = new(8192);
        public readonly List<float> Custom1 = new(8192);
        public readonly List<Vector2> Uv = new(2048);
        public readonly List<Vector2> GeographicUv = new(2048);
        public readonly List<int> Indices = new(12288);
        public (double Height, double Raw, bool Valid)[] GlobeSamples = Array.Empty<(double, double, bool)>();
        public (double Height, double Raw)[] FlatSamples = Array.Empty<(double, double)>();
        public double[] ParentHeights = Array.Empty<double>();
        public Vector3[] ParentNormals = Array.Empty<Vector3>();
        public Vector3[] ParentGlobePositions = Array.Empty<Vector3>();
        public Vector3[] ParentGlobeNormals = Array.Empty<Vector3>();
    }

    private sealed class BuiltChunkData
    {
        public required Vector2I Key { get; init; }
        public required int Lod { get; init; }
        public required ChunkBufferSet Buffers { get; init; }
        public Vector3[] Vertices => Buffers.Vertices;
        public Vector3[] Normals => Buffers.Normals;
        public int[] Indices => Buffers.Indices;
        public float[]? Custom0 => Buffers.Custom0;
        public float[]? Custom1 => Buffers.Custom1;
        public Vector2[]? Uv => Buffers.Uv;
        public Vector2[]? GeographicUv => Buffers.GeographicUv;
        public required bool IsMorph { get; init; }
        public required bool HasRockPotential { get; init; }
    }

    private ChunkBufferSet RentChunkBuffers(
        int lod, bool poolable, int vertexCount, int indexCount, bool needMorph, bool needUv, bool needGeoUv)
    {
        if (poolable && (uint)lod < ChunkPoolLods)
        {
            ConcurrentBag<ChunkBufferSet> pool = _chunkBufferPools[lod];
            while (pool.TryTake(out ChunkBufferSet? buf))
            {
                if (buf.VertexCount == vertexCount
                    && buf.IndexCount == indexCount
                    && (buf.Custom0 is not null) == needMorph
                    && (buf.Uv is not null) == needUv
                    && (buf.GeographicUv is not null) == needGeoUv)
                {
                    return buf;
                }
            }
        }

        return new ChunkBufferSet
        {
            PoolLod = poolable && (uint)lod < ChunkPoolLods ? lod : -1,
            VertexCount = vertexCount,
            IndexCount = indexCount,
            Vertices = new Vector3[vertexCount],
            Normals = new Vector3[vertexCount],
            Indices = new int[indexCount],
            Custom0 = needMorph ? new float[vertexCount * 4] : null,
            Custom1 = needMorph ? new float[vertexCount * 4] : null,
            Uv = needUv ? new Vector2[vertexCount] : null,
            GeographicUv = needGeoUv ? new Vector2[vertexCount] : null,
        };
    }

    private void ReturnChunkBuffers(BuiltChunkData data)
    {
        ChunkBufferSet buf = data.Buffers;
        int lod = buf.PoolLod;
        if ((uint)lod < ChunkPoolLods && _chunkBufferPools[lod].Count < MaxPooledChunkBuffersPerLod)
        {
            _chunkBufferPools[lod].Add(buf);
        }
    }

    /// <summary>Builds every chunk around a position immediately (used at spawn).</summary>
    public void Prewarm(Vector3 focus)
    {
        if (!_ready)
        {
            return;
        }

        long prewarmStart = Stopwatch.GetTimestamp();
        if (Math.Abs(focus.X - _focus.X) > 1e-3 || Math.Abs(focus.Z - _focus.Z) > 1e-3
            || double.IsNaN(_lastNearCenterEast))
        {
            SetFocus(focus, immediatePatches: true);
        }

        _pendingChunks.Clear();
        _nextPendingChunk = 0;
        Interlocked.Increment(ref _chunkGeneration);
        _inFlightChunks.Clear();
        while (_chunkResults.TryDequeue(out BuiltChunkResult? stale))
        {
            ReturnChunkBuffers(stale.Data);
        }
        ComputeDesired();
        QueueOutOfRangeChunks();
        EvictPendingChunks(int.MaxValue);

        var toBuild = new List<(Vector2I Key, int Lod)>(_desired.Count);
        foreach ((Vector2I key, int lod) in _desired)
        {
            if (_chunks.TryGetValue(key, out Chunk? existing) && existing.Lod == lod)
            {
                continue;
            }

            toBuild.Add((key, lod));
        }

        long nearStart = Stopwatch.GetTimestamp();
        if (toBuild.Count > 1)
        {
            var built = new BuiltChunkData[toBuild.Count];
            Parallel.For(0, toBuild.Count, idx =>
            {
                (Vector2I key, int lod) = toBuild[idx];
                double east = -_mapHalfMeters + key.X * ChunkSizeMeters;
                double north = -_mapHalfMeters + key.Y * ChunkSizeMeters;
                built[idx] = BuildChunkData(key, lod, east, north, ChunkSizeMeters, 25 << lod);
            });

            for (int idx = 0; idx < built.Length; idx++)
            {
                ApplyChunkData(built[idx]);
            }
        }
        else if (toBuild.Count == 1)
        {
            ApplyChunk(toBuild[0].Key, toBuild[0].Lod);
        }
        double nearMs = ElapsedMilliseconds(nearStart);

        long farStart = Stopwatch.GetTimestamp();
        _farTerrain?.Prewarm(focus.X, -focus.Z, _outerViewMeters);
        _farWater?.Prewarm();
        _waterways?.Prewarm(focus.X, -focus.Z);
        double farMs = ElapsedMilliseconds(farStart);

        CollectCompletedDetail();

        GD.Print($"[terrain] prewarm chunks={toBuild.Count} near={nearMs:0.0} ms "
                 + $"far={farMs:0.0} ms total={ElapsedMilliseconds(prewarmStart):0.0} ms");
    }

    internal void CollectCompletedDetail()
    {
        if (_patchManager?.Detail is { } detail && detail.CollectCompleted() && detail.DetailOrthoChanged)
        {
            ApplyDetailOrtho();
        }
    }

    /// <summary>
    /// Drops out-of-range near chunks, synchronously builds every desired near chunk at its
    /// exact LOD, and optionally rebuilds the far terrain mesh. Used by TerrainLodCapture.
    /// </summary>
    internal void RefreshAndPrewarm(Vector3 focus, bool rebuildFar = true)
    {
        if (!_ready)
            return;

        SetFocus(focus, immediatePatches: true);
        RefreshChunks();
        EvictPendingChunks(int.MaxValue);
        while (_nextPendingChunk < _pendingChunks.Count)
        {
            Vector2I key = _pendingChunks[_nextPendingChunk++];
            ApplyChunk(key, _desired[key]);
        }

        if (rebuildFar)
            _farTerrain?.Prewarm(focus.X, -focus.Z, _outerViewMeters);
    }

    /// <summary>Toggles terrain LOD debug mode on the live material and every resident mesh.</summary>
    internal void SetLodDebugOverride(int mode)
    {
        _lodDebug = mode;
        SetTerrainParameter("lod_debug", mode);
        if (mode == 1)
        {
            foreach (Chunk chunk in _chunks.Values)
                SetChunkLodTint(chunk.Node, chunk.Lod);
            _farTerrain?.SetLodTint();
        }
    }

    /// <summary>
    /// Samples the rendered terrain surface (near chunk if resident, else far mesh) at
    /// absolute ENU (east, north), returning orthometric height and ENU normal.
    /// </summary>
    internal bool SampleRenderedSurface(
        double east, double north, out double height, out Vector3 normal, out string sourceLabel)
    {
        Vector2I key = ChunkCenter(new Vector3((float)east, 0.0f, (float)-north));
        if (_chunks.TryGetValue(key, out Chunk? chunk) && chunk.Node.Mesh is ArrayMesh mesh)
        {
            if (SampleChunkMesh(key, mesh, east, north, out height, out normal))
            {
                sourceLabel = $"near_lod{chunk.Lod}_{25 << chunk.Lod}m";
                return true;
            }
        }

        if (_farTerrain is not null && _farTerrain.SampleRenderedSurface(
                east, north, _focus.X, -_focus.Z, out height, out normal, out string ringLabel))
        {
            sourceLabel = ringLabel;
            return true;
        }

        height = 0.0;
        normal = Vector3.Up;
        sourceLabel = "none";
        return false;
    }

    private bool SampleChunkMesh(
        Vector2I key, ArrayMesh mesh, double east, double north, out double height, out Vector3 normal)
    {
        height = 0.0;
        normal = Vector3.Up;
        using var arrays = mesh.SurfaceGetArrays(0);
        var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
        var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
        float[]? c0 = arrays[(int)Mesh.ArrayType.Custom0].VariantType == Variant.Type.PackedFloat32Array
            ? arrays[(int)Mesh.ArrayType.Custom0].AsFloat32Array() : null;
        float[]? c1 = arrays[(int)Mesh.ArrayType.Custom1].VariantType == Variant.Type.PackedFloat32Array
            ? arrays[(int)Mesh.ArrayType.Custom1].AsFloat32Array() : null;
        double focusEast = _focus.X;
        double focusNorth = -_focus.Z;

        if (Globe is { } globe)
        {
            var uvs = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            double half = ChunkSizeMeters / 2.0;
            double cEast = -_mapHalfMeters + key.X * ChunkSizeMeters + half;
            double cNorth = -_mapHalfMeters + key.Y * ChunkSizeMeters + half;
            var p = new Vector2((float)(east - cEast), (float)(cNorth - north));
            Vector3 MorphedPosG(int idx)
            {
                if (c0 is null || c1 is null) return vertices[idx];
                double ve = cEast + uvs[idx].X, vn = cNorth - uvs[idx].Y;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
            }
            Vector3 MorphedNrmG(int idx)
            {
                if (c0 is null || c1 is null) return normals[idx];
                double ve = cEast + uvs[idx].X, vn = cNorth - uvs[idx].Y;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return (normals[idx] + new Vector3(c1[o], c1[o + 1], c1[o + 2]) * m).Normalized();
            }
            for (int i = 0; i < indices.Length; i += 3)
            {
                int a = indices[i], b = indices[i + 1], c = indices[i + 2];
                Vector2 ab = uvs[b] - uvs[a], ac = uvs[c] - uvs[a], ap = p - uvs[a];
                float denom = ab.Cross(ac);
                if (Math.Abs(denom) < 1e-8f) continue;
                float wB = ap.Cross(ac) / denom, wC = ab.Cross(ap) / denom, wA = 1.0f - wB - wC;
                if (wA >= -1e-3f && wB >= -1e-3f && wC >= -1e-3f)
                {
                    Vector3 v = MorphedPosG(a) * wA + MorphedPosG(b) * wB + MorphedPosG(c) * wC;
                    Vector3 n = (MorphedNrmG(a) * wA + MorphedNrmG(b) * wB + MorphedNrmG(c) * wC).Normalized();
                    var anchor = globe.UnitAt(cEast, cNorth).Basis;
                    var surface = globe.SurfaceAt(east, north);
                    var ecefPos = anchor.Origin + anchor.ToEcefVector(SimBridge.ToSim(v));
                    height = (ecefPos - surface.Origin).Dot(surface.Up) - ChunkLiftMeters;
                    var ecefN = anchor.ToEcefVector(SimBridge.ToSim(n));
                    normal = new Vector3(
                        (float)ecefN.Dot(surface.East),
                        (float)ecefN.Dot(surface.Up),
                        (float)-ecefN.Dot(surface.North)).Normalized();
                    return true;
                }
            }
            return false;
        }

        Vector3 MorphedPosF(int idx)
        {
            if (c0 is null || c1 is null) return vertices[idx];
            double ve = vertices[idx].X, vn = -vertices[idx].Z;
            int o = idx * 4;
            float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
            return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
        }
        Vector3 MorphedNrmF(int idx)
        {
            if (c0 is null || c1 is null) return normals[idx];
            double ve = vertices[idx].X, vn = -vertices[idx].Z;
            int o = idx * 4;
            float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
            return (normals[idx] + new Vector3(c1[o], c1[o + 1], c1[o + 2]) * m).Normalized();
        }
        var pf = new Vector2((float)east, (float)-north);
        for (int i = 0; i < indices.Length; i += 3)
        {
            int a = indices[i], b = indices[i + 1], c = indices[i + 2];
            Vector2 va = new(vertices[a].X, vertices[a].Z);
            Vector2 vb = new(vertices[b].X, vertices[b].Z);
            Vector2 vc = new(vertices[c].X, vertices[c].Z);
            Vector2 ab = vb - va, ac = vc - va, ap = pf - va;
            float denom = ab.Cross(ac);
            if (Math.Abs(denom) < 1e-8f) continue;
            float wB = ap.Cross(ac) / denom, wC = ab.Cross(ap) / denom, wA = 1.0f - wB - wC;
            if (wA >= -1e-3f && wB >= -1e-3f && wC >= -1e-3f)
            {
                height = (MorphedPosF(a) * wA + MorphedPosF(b) * wB + MorphedPosF(c) * wC).Y;
                normal = (MorphedNrmF(a) * wA + MorphedNrmF(b) * wB + MorphedNrmF(c) * wC).Normalized();
                return true;
            }
        }
        return false;
    }

    public int ResidentChunks => _chunks.Count;
    public int PendingChunkCount => Math.Max(0, _pendingChunks.Count - _nextPendingChunk) + _inFlightChunks.Count + (_farTerrain?.IsPending == true ? 1 : 0);
    public int PendingWaterCount => (_waterways?.IsPending == true ? 1 : 0) + (_farWater?.IsPending == true ? 1 : 0);
    public int PendingOrthoCount => (_patchManager?.Detail?.HasPendingOrtho == true ? 1 : 0) + (_geodeticImagery?.HasPending == true ? 1 : 0);

    public void SetFocus(Vector3 focus, bool immediatePatches = false)
    {
        _focus = focus;
        ApplyTerrainFocus();
        _geodeticImagery?.SetFocus(focus.X, -focus.Z, immediatePatches);
        if (!immediatePatches)
        {
            GeographicTerrain?.QueueInset30Prefetch(focus.X, -focus.Z, _insetPrefetchStop.Token);
            GeographicCollision?.QueueInset30Prefetch(focus.X, -focus.Z, _insetPrefetchStop.Token);
        }
        _waterways?.SetFocus(focus.X, -focus.Z);
        _farWater?.SetFocus(focus.X, -focus.Z, _outerViewMeters);

        if (_patchManager is not null)
        {
            long start = Stopwatch.GetTimestamp();
            bool changed = _patchManager.SetFocus(
                focus.X, -focus.Z, immediatePatches);
            double elapsedMs = ElapsedMilliseconds(start);
            // Stream-stall: the patch-manager focus update (mountain patch loads) is
            // main-thread; count it against the shared budget and trace it so a focus
            // hitch names the terrain in --perf-trace.
            StreamBudget.Consume(elapsedMs);
            PerfTrace.AddTerrain(elapsedMs);
            if (elapsedMs > _worstFocusUpdateMs)
            {
                _worstFocusUpdateMs = elapsedMs;
            }

            if (elapsedMs > SlowFocusUpdateMilliseconds)
            {
                GD.Print($"[stream] focus update {elapsedMs:0.0} ms "
                         + $"(changed={changed})");
            }

            if (changed)
            {
                OnTerrainSetChanged();
            }
        }

        UpdateInsets();
        _farTerrain?.SetFocus(focus.X, -focus.Z);
        if (_ready)
        {
            double nearE = TerrainLodMath.SnapNearCenter(focus.X);
            double nearN = TerrainLodMath.SnapNearCenter(-focus.Z);
            if (nearE != _lastNearCenterEast || nearN != _lastNearCenterNorth)
            {
                _lastNearCenterEast = nearE;
                _lastNearCenterNorth = nearN;
                _updateTimer = 0.0;
                RefreshChunks();
            }
        }
        if (_seaNode is not null && Globe is null)
        {
            // Keep the curved sea centred on the player. A fixed continental-size
            // plane would have 100 km cells at 16,000 km and linear-interpolate the
            // curvature into visible ridges.
            _seaNode.Position = new Vector3(focus.X, 0.3f, focus.Z);
        }
    }

    /// <summary>
    /// Altitude-dependent visible range in metres (spec 0015). The far mesh and the
    /// fog follow it; the camera far plane is set by the caller.
    /// </summary>
    public void SetViewRange(double outerMeters)
    {
        double clamped = FarTerrainLod.ClampOuter(outerMeters, Globe);
        bool changed = Math.Abs(clamped - _outerViewMeters) > 1.0;
        _outerViewMeters = clamped;
        _farTerrain?.SetOuterRadius(_outerViewMeters);
        if (changed && _seaNode is not null && Globe is null)
        {
            _seaNode.Mesh = BuildSeaMesh();
        }
        _seaMaterial?.SetShaderParameter("globe_outer_m", (float)_outerViewMeters);
    }

    public double OuterViewMeters => _outerViewMeters;
    public FarTerrainLod? FarTerrain => _farTerrain;

    private static double ElapsedMilliseconds(long startTimestamp) =>
        (Stopwatch.GetTimestamp() - startTimestamp) * 1000.0 / Stopwatch.Frequency;

    /// <summary>
    /// Re-syncs inset textures, rebuilds the far mesh and invalidates affected near
    /// chunks after the resident patch set or the detail tile ring changed. Called
    /// only on an actual load/unload, never per frame.
    /// </summary>
    private void OnTerrainSetChanged()
    {
        if (_patchManager is null)
        {
            return;
        }

        bool patchesChanged = _patchManager.Changes.Count > 0;
        bool detailChanged = _patchManager.DetailChanged;
        bool detailFocusChanged = _patchManager.DetailFocusChanged;
        if (detailChanged && Globe is not null && _patchManager.Detail is { IsFullMode: false } detail)
        {
            // Prefetch evictions can oscillate with heading jitter. Outside the
            // focus 3x3, the detail height has zero weight in both mesh builders.
            // A focus-tile change still invalidates the meshes.
            detailChanged = false;
            for (int i = 0; i < detail.Changes.Count; i++)
            {
                DetailTileChange change = detail.Changes[i];
                if (Math.Abs(change.X - detail.FocusTileX) <= 1
                    && Math.Abs(change.Y - detail.FocusTileY) <= 1)
                {
                    detailChanged = true;
                    break;
                }
            }
        }

        if (patchesChanged)
        {
            foreach (PatchChange change in _patchManager.Changes)
            {
                InvalidatePatchArea(change.Patch);
            }

            SyncInsets();
        }

        if (detailFocusChanged || detailChanged)
        {
            // Only the 20 km neighbourhood depends on the new fade ring / newly
            // resident tiles; the rest of the (already coarse) theatre is left alone.
            MarkChunksStale(_focus.X, -_focus.Z, DetailInvalidateRadiusMeters);
        }

        if (patchesChanged || detailFocusChanged || detailChanged)
        {
            if (_legacyFar)
            {
                RebuildBaseMesh();
            }
            else
            {
                // Patch/tile heights changed under the far field; re-sample it.
                _farTerrain?.Invalidate();
            }
        }

        if (patchesChanged)
        {
            GD.Print($"Terrain: resident patches {_patchManager.ResidentPatchCount}/"
                     + $"{MountainPatchManager.MaxResidentPatches}, "
                     + $"{_patchManager.ResidentHeightmapMegabytes:0.0} MB heightmaps");
        }

        if (_patchManager.DetailOrthoChanged)
        {
            ApplyDetailOrtho();
        }

        if (detailChanged)
        {
            GD.Print($"Terrain: detail tiles resident "
                     + $"{_patchManager.ResidentDetailTileCount}/"
                     + $"{TiledDetailTerrain.MaxResidentTiles}, "
                     + $"{_patchManager.ResidentDetailMegabytes:0.0} MB");
        }
    }

    /// <summary>
    /// Marks nearby near-mesh chunks for a rebuild without removing their nodes.
    /// The old mesh stays visible until the rebuild budget replaces it, so a
    /// detail focus-tile change never leaves a hole in the near field.
    /// </summary>
    private void MarkChunksStale(double east, double north, double radius)
    {
        Interlocked.Increment(ref _chunkGeneration);
        _inFlightChunks.Clear();
        foreach ((Vector2I key, Chunk chunk) in _chunks)
        {
            double chunkEast = -_mapHalfMeters + (key.X + 0.5) * ChunkSizeMeters;
            double chunkNorth = -_mapHalfMeters + (key.Y + 0.5) * ChunkSizeMeters;
            if (Math.Abs(chunkEast - east) <= radius
                && Math.Abs(chunkNorth - north) <= radius)
            {
                chunk.Lod = -1;
            }
        }
    }

    /// <summary>
    /// Retains nearby meshes during a patch change until their replacements are ready.
    /// </summary>
    private void InvalidatePatchArea(MountainPatch patch)
    {
        Interlocked.Increment(ref _chunkGeneration);
        _inFlightChunks.Clear();
        if (_chunks.Count == 0)
        {
            return;
        }

        double minEast = patch.OffsetEast - patch.HalfExtent - ChunkSizeMeters;
        double maxEast = patch.OffsetEast + patch.HalfExtent + ChunkSizeMeters;
        double minNorth = patch.OffsetNorth - patch.HalfExtent - ChunkSizeMeters;
        double maxNorth = patch.OffsetNorth + patch.HalfExtent + ChunkSizeMeters;

        foreach (Vector2I key in _chunks.Keys)
        {
            double east = -_mapHalfMeters + (key.X + 0.5) * ChunkSizeMeters;
            double north = -_mapHalfMeters + (key.Y + 0.5) * ChunkSizeMeters;
            if (east < minEast || east > maxEast || north < minNorth || north > maxNorth)
            {
                continue;
            }

            _chunks[key].Lod = -1;
        }
    }

    private void RebuildBaseMesh()
    {
        if (_baseNode is null)
        {
            return;
        }

        _baseNode.Mesh = BuildGridMesh(
            -_mapHalfMeters, -_mapHalfMeters, _mapSizeMeters, _baseStepMeters);
    }

    /// <summary>
    /// Far-field height: the same carve/water rules as the near chunks, so a coastline
    /// or lake does not turn into land at 10 km. Coarse rows do not get the narrow
    /// bank shoulder; the rendered water plane covers the difference.
    /// </summary>
    private double FarMeshHeightAt(double east, double north)
    {
        double height = ProfileHeight(east, north, 0, out double raw);
        double seaHeight = _profiledTerrain?.Waterways?.Covers(east, north) == true
            ? raw : height;
        bool water = _profiledTerrain?.Waterways?.IsInland(east, north) == true
            ? _waterMask?.ClassAt(east, north) == WaterClass.Water
            : _waterMask?.IsWater(east, north, seaHeight) ?? seaHeight <= 0.5;
        return water ? -10.0 : height;
    }

    /// <summary>
    /// World-stationary geodetic height source keyed by clipmap ring index:
    /// Ring 0 (400 m, 7.2–19.2 km) matches near chunks (h1200 + 30 m inset);
    /// Rings 1–2 (800/1,600 m, 19–77 km) sample the prefetched 3×3 h1200 pages;
    /// Ring 3 (3,200 m, 77–154 km) samples h300; Ring 4+ samples h75.
    /// </summary>
    private double GeographicFarRingHeightAt(double east, double north, int ringIndex)
    {
        if (ringIndex == 0)
            return FarMeshHeightAt(east, north);
        int density = ringIndex <= 2 ? GeodeticTerrain.Fine
            : ringIndex == 3 ? GeodeticTerrain.Mid
            : GeodeticTerrain.Coarse;
        double h = GeographicTerrain!.HeightAt(east, north, density, includeInset30: false);
        return MeshWaterHeight(east, north, h, h);
    }

    public override void _Process(double delta)
    {
        if (!_ready)
        {
            return;
        }

        if (delta > HitchThresholdSeconds)
        {
            _hitchCount++;
            _worstFrameMs = Math.Max(_worstFrameMs, delta * 1000.0);
            if (!DisplayServer.GetName().Equals("headless", StringComparison.OrdinalIgnoreCase)
                && (_hitchCount <= 5 || _hitchCount % 25 == 0))
            {
                GD.Print($"[stream] main-thread hitch {_hitchCount}: "
                         + $"{delta * 1000.0:0} ms since build "
                         + $"{ElapsedMilliseconds(_startedTimestamp) / 1000.0:0.0} s");
            }
        }

        _geodeticImagery?.Update();
        if (_patchManager is not null && _patchManager.CollectCompleted())
        {
            OnTerrainSetChanged();
        }
        DrainPendingInsets();
        UpdateWaterNightAndWeather();
        _updateTimer += delta;
        if (_updateTimer >= 0.75)
        {
            _updateTimer = 0.0;
            RefreshChunks();
        }

        UpdateChunks(); // each ApplyChunk consumes and traces its own time
    }

    private void RefreshChunks()
    {
        ComputeDesired();
        QueueOutOfRangeChunks();

        _pendingChunks.Clear();
        _nextPendingChunk = 0;
        foreach ((Vector2I key, int lod) in _desired)
        {
            if ((!_chunks.TryGetValue(key, out Chunk? existing) || existing.Lod != lod)
                && !_inFlightChunks.Contains(key))
                _pendingChunks.Add(key);
        }
        // A stale mesh still covers the ground. Rebuilding it ahead of a missing
        // chunk can starve the moving edge of the near field after a ring change.
        _pendingChunks.Sort(ComparePendingChunks);
    }

    private void QueueOutOfRangeChunks()
    {
        foreach (Vector2I key in _chunks.Keys)
        {
            if (!_desired.ContainsKey(key) && _pendingRemovalsSet.Add(key))
            {
                _pendingRemovals.Enqueue(key);
            }
        }
    }

    private void EvictPendingChunks(int maxCount)
    {
        int evicted = 0;
        while (evicted < maxCount && _pendingRemovals.Count > 0)
        {
            Vector2I key = _pendingRemovals.Dequeue();
            _pendingRemovalsSet.Remove(key);
            if (_desired.ContainsKey(key))
            {
                continue;
            }

            if (_chunks.TryGetValue(key, out Chunk? chunk))
            {
                chunk.Node.Visible = false;
                chunk.Node.Mesh = null;
                _chunkNodePool.Push(chunk.Node);
                _chunks.Remove(key);
                evicted++;
            }
        }
    }

    private void UpdateChunks()
    {
        EvictPendingChunks(MaxChunkEvictionsPerFrame);
        long currentGen = Interlocked.Read(ref _chunkGeneration);
        while (_inFlightChunks.Count < MaxInFlightChunks && _nextPendingChunk < _pendingChunks.Count)
        {
            Vector2I key = _pendingChunks[_nextPendingChunk++];
            if (!_desired.TryGetValue(key, out int lod))
            {
                continue;
            }

            if (_chunks.TryGetValue(key, out Chunk? existing) && existing.Lod == lod)
            {
                continue;
            }

            if (!_inFlightChunks.Add(key))
            {
                continue;
            }

            try
            {
                _chunkWork.Add(new ChunkJob(key, lod, currentGen));
            }
            catch (InvalidOperationException)
            {
                _inFlightChunks.Remove(key);
                break;
            }
        }

        if (_chunkResults.IsEmpty)
        {
            return;
        }

        long buildStart = Stopwatch.GetTimestamp();
        double budget = StreamBudget.Clamp(ChunkApplyBudgetMilliseconds);
        int applied = 0;
        while (applied < BuildsPerUpdate && _chunkResults.TryDequeue(out BuiltChunkResult? result))
        {
            bool appliedThis = false;
            if (result.Generation == currentGen)
            {
                _inFlightChunks.Remove(result.Data.Key);
                if (_desired.TryGetValue(result.Data.Key, out int desiredLod)
                    && desiredLod == result.Data.Lod
                    && (!_chunks.TryGetValue(result.Data.Key, out Chunk? existing)
                        || existing.Lod != result.Data.Lod))
                {
                    ApplyChunkData(result.Data);
                    applied++;
                    appliedThis = true;
                }
            }

            if (!appliedThis)
            {
                ReturnChunkBuffers(result.Data);
            }

            if (ElapsedMilliseconds(buildStart) >= budget || StreamBudget.RemainingMilliseconds < 0.5)
            {
                break;
            }
        }

        double buildMs = ElapsedMilliseconds(buildStart);
        StreamBudget.Consume(buildMs);
        PerfTrace.AddTerrain(buildMs);
    }

    private void ChunkWorkerLoop()
    {
        while (!_chunkStopping)
        {
            ChunkJob job;
            try
            {
                job = _chunkWork.Take();
            }
            catch (ObjectDisposedException)
            {
                break;
            }
            catch (InvalidOperationException)
            {
                break;
            }

            if (job.Generation != Interlocked.Read(ref _chunkGeneration))
            {
                continue;
            }

            try
            {
                double east = -_mapHalfMeters + job.Key.X * ChunkSizeMeters;
                double north = -_mapHalfMeters + job.Key.Y * ChunkSizeMeters;
                BuiltChunkData data = BuildChunkData(
                    job.Key, job.Lod, east, north, ChunkSizeMeters, 25 << job.Lod, _workerScratch);
                _chunkResults.Enqueue(new BuiltChunkResult { Data = data, Generation = job.Generation });
            }
            catch (Exception error)
            {
                GD.PushError($"Terrain chunk build failed {job.Key}: {error}");
            }
        }
    }

    private int ComparePendingChunks(Vector2I a, Vector2I b)
    {
        int coverage = _chunks.ContainsKey(a).CompareTo(_chunks.ContainsKey(b));
        return coverage != 0 ? coverage : ChunkDistanceSquared(a).CompareTo(ChunkDistanceSquared(b));
    }

    private double ChunkDistanceSquared(Vector2I key)
    {
        double dx = -_mapHalfMeters + (key.X + 0.5) * ChunkSizeMeters - _focus.X;
        double dz = -_mapHalfMeters + (key.Y + 0.5) * ChunkSizeMeters + _focus.Z;
        return dx * dx + dz * dz;
    }

    private void ApplyChunk(Vector2I key, int lod)
    {
        double east = -_mapHalfMeters + key.X * ChunkSizeMeters;
        double north = -_mapHalfMeters + key.Y * ChunkSizeMeters;
        BuiltChunkData data = BuildChunkData(key, lod, east, north, ChunkSizeMeters, 25 << lod);
        ApplyChunkData(data);
    }

    private void ApplyChunkData(BuiltChunkData data)
    {
        Vector2I key = data.Key;
        int lod = data.Lod;
        double east = -_mapHalfMeters + key.X * ChunkSizeMeters;
        double north = -_mapHalfMeters + key.Y * ChunkSizeMeters;
        ArrayMesh mesh = CreateChunkMesh(data);
        bool hasRockPotential = data.HasRockPotential;
        ReturnChunkBuffers(data);

        ShaderMaterial chunkMaterial = hasRockPotential ? _material : _lowlandMaterial;
        GeometryInstance3D.ShadowCastingSetting castShadow = (hasRockPotential && lod == 0)
            ? GeometryInstance3D.ShadowCastingSetting.On
            : GeometryInstance3D.ShadowCastingSetting.Off;
        if (_chunks.TryGetValue(key, out Chunk? chunk))
        {
            chunk.Node.Mesh = mesh;
            chunk.Lod = lod;
            chunk.Node.MaterialOverride = chunkMaterial;
            chunk.Node.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
            chunk.Node.SetInstanceShaderParameter("rock_chunk_enable", hasRockPotential ? 1.0f : 0.0f);
            if (_lodDebug == 1)
                SetChunkLodTint(chunk.Node, lod);
            chunk.Node.CastShadow = castShadow;
            return;
        }

        MeshInstance3D node = _chunkNodePool.Count > 0 ? _chunkNodePool.Pop() : new MeshInstance3D();
        node.Name = $"Chunk_{key.X}_{key.Y}";
        node.Mesh = mesh;
        node.MaterialOverride = chunkMaterial;
        node.Layers = 1u | TerrainDecalLayer;
        node.GIMode = GeometryInstance3D.GIModeEnum.Disabled;
        node.CastShadow = castShadow;
        node.Position = new Vector3(0.0f, ChunkLiftMeters, 0.0f);
        node.Visible = true;
        node.SetInstanceShaderParameter("rock_chunk_enable", hasRockPotential ? 1.0f : 0.0f);
        if (node.GetParent() is null)
            AddChild(node);
        Globe?.Place(node, east + ChunkSizeMeters / 2.0, north + ChunkSizeMeters / 2.0,
            gridUv: true, exactMesh: true);
        if (_lodDebug == 1)
            SetChunkLodTint(node, lod);
        _chunks[key] = new Chunk { Node = node, Lod = lod };
    }

    private static void SetChunkLodTint(MeshInstance3D node, int lod)
    {
        node.SetInstanceShaderParameter("lod_tint", lod switch
        {
            0 => new Vector3(0.1f, 0.8f, 0.2f),
            1 => new Vector3(0.7f, 0.8f, 0.1f),
            2 => new Vector3(0.9f, 0.35f, 0.1f),
            _ => new Vector3(0.8f, 0.1f, 0.1f),
        });
    }

    private void ComputeDesired()
    {
        _desired.Clear();
        double nearCenterE = TerrainLodMath.SnapNearCenter(_focus.X);
        double nearCenterN = TerrainLodMath.SnapNearCenter(-_focus.Z);
        double minE = nearCenterE - TerrainLodMath.NearHalfMeters;
        double maxE = nearCenterE + TerrainLodMath.NearHalfMeters;
        double minN = nearCenterN - TerrainLodMath.NearHalfMeters;
        double maxN = nearCenterN + TerrainLodMath.NearHalfMeters;

        int minCx = Math.Clamp((int)Math.Round((minE + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);
        int maxCx = Math.Clamp((int)Math.Round((maxE + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);
        int minCy = Math.Clamp((int)Math.Round((minN + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);
        int maxCy = Math.Clamp((int)Math.Round((maxN + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis);

        for (int cy = minCy; cy < maxCy; cy++)
        {
            double chunkNorth = -_mapHalfMeters + (cy + 0.5) * ChunkSizeMeters;
            double dn = Math.Abs(chunkNorth + _focus.Z);
            for (int cx = minCx; cx < maxCx; cx++)
            {
                double chunkEast = -_mapHalfMeters + (cx + 0.5) * ChunkSizeMeters;
                double dBox = Math.Max(Math.Abs(chunkEast - _focus.X), dn);

                int lod = dBox <= 2_500.0 ? 0
                    : dBox <= 5_000.0 ? 1
                    : dBox <= 8_000.0 ? 2
                    : 3;
                _desired[new Vector2I(cx, cy)] = lod;
            }
        }
    }

    private Vector2I ChunkCenter(Vector3 focus)
    {
        int cx = (int)Math.Clamp(
            Math.Floor((focus.X + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis - 1);
        int cy = (int)Math.Clamp(
            Math.Floor((-focus.Z + _mapHalfMeters) / ChunkSizeMeters), 0, _chunksPerAxis - 1);
        return new Vector2I(cx, cy);
    }

    private const Mesh.ArrayFormat MorphVertexFormat = (Mesh.ArrayFormat)(
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom0Shift) |
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom1Shift));

    private void ApplyTerrainFocus()
    {
        if (_material is null)
            return;
        float fx = (float)(_focus.X - (_renderOrigin?.East ?? 0.0));
        float fz = (float)(_focus.Z + (_renderOrigin?.North ?? 0.0));
        SetTerrainParameter(ParamTerrainFocus, new Vector2(fx, fz));
    }

    private double SampleNearLevel(double east, double north, int stepMeters, out Vector3 normalGodot)
    {
        if (stepMeters >= 400)
        {
            double h = TerrainLodMath.SampleCrestAndNormal(
                FarMeshHeightAt, east, north, stepMeters, out Vec3 nEnu);
            normalGodot = new Vector3((float)nEnu.X, (float)nEnu.Z, (float)-nEnu.Y).Normalized();
            return h;
        }

        if (stepMeters >= 200)
        {
            double h = TerrainLodMath.SampleCrestAndNormal(
                (e, n) => GridVertexHeight(e, n, stepMeters), east, north, stepMeters, out Vec3 nEnu);
            normalGodot = new Vector3((float)nEnu.X, (float)nEnu.Z, (float)-nEnu.Y).Normalized();
            return h;
        }

        double height = GridVertexHeight(east, north, stepMeters);
        int normalStep = Math.Min(stepMeters, 50);
        double west = ProfileHeight(east - normalStep, north, normalStep, out _);
        double eastH = ProfileHeight(east + normalStep, north, normalStep, out _);
        double south = ProfileHeight(east, north - normalStep, normalStep, out _);
        double northH = ProfileHeight(east, north + normalStep, normalStep, out _);
        normalGodot = new Vector3(
            (float)(-(eastH - west) / (2.0 * normalStep)),
            1.0f,
            (float)((northH - south) / (2.0 * normalStep))).Normalized();
        return height;
    }

    private readonly struct ParentLevelGrid
    {
        public readonly double MinEast;
        public readonly double MinNorth;
        public readonly int Step;
        public readonly int Cols;
        public readonly int Rows;
        public readonly double[] Heights;
        public readonly Vector3[] Normals;
        public readonly Vector3[]? GlobePositions;
        public readonly Vector3[]? GlobeNormals;

        public ParentLevelGrid(
            double minEast, double minNorth, int step, int cols, int rows,
            double[] heights, Vector3[] normals,
            Vector3[]? globePositions = null, Vector3[]? globeNormals = null)
        {
            MinEast = minEast;
            MinNorth = minNorth;
            Step = step;
            Cols = cols;
            Rows = rows;
            Heights = heights;
            Normals = normals;
            GlobePositions = globePositions;
            GlobeNormals = globeNormals;
        }

        public void InterpolateFlat(double east, double north, out double height, out Vector3 normal)
        {
            double fx = (east - MinEast) / Step;
            double fy = (north - MinNorth) / Step;
            int ix = Math.Clamp((int)Math.Floor(fx), 0, Cols - 2);
            int iy = Math.Clamp((int)Math.Floor(fy), 0, Rows - 2);
            double tx = Math.Clamp(fx - ix, 0.0, 1.0);
            double ty = Math.Clamp(fy - iy, 0.0, 1.0);
            int a = iy * Cols + ix, b = a + 1, c = a + Cols, d = c + 1;
            if (tx + ty <= 1.0)
            {
                double wB = tx, wC = ty, wA = 1.0 - wB - wC;
                height = Heights[a] * wA + Heights[b] * wB + Heights[c] * wC;
                normal = (Normals[a] * (float)wA + Normals[b] * (float)wB + Normals[c] * (float)wC).Normalized();
            }
            else
            {
                double wC = 1.0 - tx, wB = 1.0 - ty, wD = 1.0 - wB - wC;
                height = Heights[d] * wD + Heights[c] * wC + Heights[b] * wB;
                normal = (Normals[d] * (float)wD + Normals[c] * (float)wC + Normals[b] * (float)wB).Normalized();
            }
        }

        public void InterpolateGlobe(double east, double north, out Vector3 pos, out Vector3 normal)
        {
            double fx = (east - MinEast) / Step;
            double fy = (north - MinNorth) / Step;
            int ix = Math.Clamp((int)Math.Floor(fx), 0, Cols - 2);
            int iy = Math.Clamp((int)Math.Floor(fy), 0, Rows - 2);
            double tx = Math.Clamp(fx - ix, 0.0, 1.0);
            double ty = Math.Clamp(fy - iy, 0.0, 1.0);
            int a = iy * Cols + ix, b = a + 1, c = a + Cols, d = c + 1;
            var ps = GlobePositions!;
            var ns = GlobeNormals!;
            if (tx + ty <= 1.0)
            {
                float wB = (float)tx, wC = (float)ty, wA = 1.0f - wB - wC;
                pos = ps[a] * wA + ps[b] * wB + ps[c] * wC;
                normal = (ns[a] * wA + ns[b] * wB + ns[c] * wC).Normalized();
            }
            else
            {
                float wC = (float)(1.0 - tx), wB = (float)(1.0 - ty), wD = 1.0f - wB - wC;
                pos = ps[d] * wD + ps[c] * wC + ps[b] * wB;
                normal = (ns[d] * wD + ns[c] * wC + ns[b] * wB).Normalized();
            }
        }
    }

    private ParentLevelGrid BuildParentLevelGrid(
        double originEast, double originNorth, int sizeMeters, int parentStep,
        ChunkBuildScratch scratch,
        GlobeRender? globe = null, GlobeGeodesy.Frame anchor = default, double liftMeters = 0.0)
    {
        double minE = Math.Floor(originEast / parentStep) * parentStep;
        double maxE = Math.Ceiling((originEast + sizeMeters) / parentStep) * parentStep;
        double minN = Math.Floor(originNorth / parentStep) * parentStep;
        double maxN = Math.Ceiling((originNorth + sizeMeters) / parentStep) * parentStep;
        int cols = Math.Max(2, (int)Math.Round((maxE - minE) / parentStep) + 1);
        int rows = Math.Max(2, (int)Math.Round((maxN - minN) / parentStep) + 1);
        int count = cols * rows;
        if (scratch.ParentHeights.Length < count)
            scratch.ParentHeights = new double[count];
        if (scratch.ParentNormals.Length < count)
            scratch.ParentNormals = new Vector3[count];
        double[] heights = scratch.ParentHeights;
        Vector3[] normals = scratch.ParentNormals;
        Vector3[]? gPos = null;
        Vector3[]? gNrm = null;
        if (globe is not null)
        {
            if (scratch.ParentGlobePositions.Length < count)
                scratch.ParentGlobePositions = new Vector3[count];
            if (scratch.ParentGlobeNormals.Length < count)
                scratch.ParentGlobeNormals = new Vector3[count];
            gPos = scratch.ParentGlobePositions;
            gNrm = scratch.ParentGlobeNormals;
        }

        for (int j = 0; j < rows; j++)
        {
            double n = minN + j * parentStep;
            for (int i = 0; i < cols; i++)
            {
                double e = minE + i * parentStep;
                int idx = j * cols + i;
                double h = SampleNearLevel(e, n, parentStep, out Vector3 nrm);
                heights[idx] = h;
                normals[idx] = nrm;
                if (globe is not null)
                {
                    var surface = globe.SurfaceAt(e, n);
                    gPos![idx] = GlobeRender.MeshPosition(anchor, surface, h + liftMeters);
                    gNrm![idx] = GlobeRender.MeshNormal(anchor, surface, nrm);
                }
            }
        }

        return new ParentLevelGrid(minE, minN, parentStep, cols, rows, heights, normals, gPos, gNrm);
    }

    private const double RockChunkMinHeightMeters = 250.0;
    private const float RockChunkMaxFlatNormalY = 0.955f; // ~17.2 deg slope threshold

    private BuiltChunkData BuildChunkData(
        Vector2I key, int lod, double originEast, double originNorth, int sizeMeters, int stepMeters,
        ChunkBuildScratch? scratch = null)
    {
        scratch ??= GetThreadScratch();
        if (Globe is { } globe)
            return BuildGlobeGridData(globe, key, lod, originEast, originNorth, sizeMeters, stepMeters, scratch);

        int quads = sizeMeters / stepMeters;
        int side = quads + 1;
        int vertexCount = side * side;
        int indexCount = quads * quads * 6;
        bool isNearChunk = sizeMeters == ChunkSizeMeters && stepMeters <= 200;
        bool hasRockPotential = !isNearChunk;
        ChunkBufferSet buffers = RentChunkBuffers(
            lod, sizeMeters == ChunkSizeMeters, vertexCount, indexCount,
            needMorph: isNearChunk, needUv: false, needGeoUv: false);
        Vector3[] vertices = buffers.Vertices;
        Vector3[] normals = buffers.Normals;
        int[] indices = buffers.Indices;

        if (!isNearChunk)
        {
            for (int j = 0; j < side; j++)
            {
                double north = originNorth + j * (double)stepMeters;
                int row = j * side;
                for (int i = 0; i < side; i++)
                {
                    double east = originEast + i * (double)stepMeters;
                    double meshHeight = GridVertexHeight(east, north, stepMeters);
                    vertices[row + i] = new Vector3((float)east, (float)meshHeight, (float)-north);

                    double west = ProfileHeight(east - stepMeters, north, stepMeters, out _);
                    double eastH = ProfileHeight(east + stepMeters, north, stepMeters, out _);
                    double south = ProfileHeight(east, north - stepMeters, stepMeters, out _);
                    double northH = ProfileHeight(east, north + stepMeters, stepMeters, out _);
                    normals[row + i] = new Vector3(
                        (float)(-(eastH - west) / (2.0 * stepMeters)),
                        1.0f,
                        (float)((northH - south) / (2.0 * stepMeters))).Normalized();
                }
            }
        }

        float[]? custom0 = buffers.Custom0;
        float[]? custom1 = buffers.Custom1;
        if (isNearChunk)
        {
            (double mStart, double mEnd) = TerrainLodMath.NearMorphBand(lod);
            ParentLevelGrid parent = BuildParentLevelGrid(
                originEast, originNorth, sizeMeters, stepMeters * 2, scratch);

            // When normalStep == stepMeters (LOD 0: 25 m, LOD 1: 50 m), adjacent finite-difference
            // samples coincide with neighbouring grid vertices; pre-sampling once cuts queries 5x.
            int pSide = side + 2;
            (double Height, double Raw)[]? flatSamples = null;
            if (stepMeters <= 50)
            {
                int needed = pSide * pSide;
                if (scratch.FlatSamples.Length < needed)
                    scratch.FlatSamples = new (double, double)[needed];
                flatSamples = scratch.FlatSamples;
            }
            if (flatSamples is not null)
            {
                for (int jj = -1; jj <= side; jj++)
                {
                    double north = originNorth + jj * (double)stepMeters;
                    int rOff = (jj + 1) * pSide;
                    for (int ii = -1; ii <= side; ii++)
                    {
                        double east = originEast + ii * (double)stepMeters;
                        double ph = ProfileHeight(east, north, stepMeters, out double raw);
                        flatSamples[rOff + (ii + 1)] = (ph, raw);
                    }
                }
            }

            for (int j = 0; j < side; j++)
            {
                double north = originNorth + j * (double)stepMeters;
                int row = j * side;
                for (int i = 0; i < side; i++)
                {
                    double east = originEast + i * (double)stepMeters;
                    double fineH;
                    Vector3 fineN;
                    if (flatSamples is not null)
                    {
                        int sIdx = (j + 1) * pSide + (i + 1);
                        (double ph, double raw) = flatSamples[sIdx];
                        fineH = MeshWaterHeight(east, north, ph, raw);
                        double west = flatSamples[sIdx - 1].Height;
                        double eastH = flatSamples[sIdx + 1].Height;
                        double south = flatSamples[sIdx - pSide].Height;
                        double northH = flatSamples[sIdx + pSide].Height;
                        fineN = new Vector3(
                            (float)(-(eastH - west) / (2.0 * stepMeters)),
                            1.0f,
                            (float)((northH - south) / (2.0 * stepMeters))).Normalized();
                    }
                    else
                    {
                        fineH = SampleNearLevel(east, north, stepMeters, out fineN);
                    }

                    parent.InterpolateFlat(east, north, out double coarseH, out Vector3 coarseN);

                    int vIdx = row + i;
                    vertices[vIdx] = new Vector3((float)east, (float)fineH, (float)-north);
                    normals[vIdx] = fineN;
                    if (!hasRockPotential && (fineH >= RockChunkMinHeightMeters || fineN.Y <= RockChunkMaxFlatNormalY))
                        hasRockPotential = true;

                    int c4 = vIdx * 4;
                    custom0![c4] = 0.0f;
                    custom0[c4 + 1] = (float)(coarseH - fineH);
                    custom0[c4 + 2] = 0.0f;
                    custom0[c4 + 3] = -(float)mStart; // negative => Chebyshev box metric
                    custom1![c4] = coarseN.X - fineN.X;
                    custom1[c4 + 1] = coarseN.Y - fineN.Y;
                    custom1[c4 + 2] = coarseN.Z - fineN.Z;
                    custom1[c4 + 3] = (float)mEnd;
                }
            }
        }

        int index = 0;
        for (int j = 0; j < quads; j++)
        {
            for (int i = 0; i < quads; i++)
            {
                int a = j * side + i;
                int b = a + 1;
                int c = a + side;
                int d = c + 1;

                // Godot front faces are clockwise when viewed from above.
                indices[index++] = a;
                indices[index++] = c;
                indices[index++] = b;
                indices[index++] = b;
                indices[index++] = c;
                indices[index++] = d;
            }
        }

        return new BuiltChunkData
        {
            Key = key,
            Lod = lod,
            Buffers = buffers,
            IsMorph = isNearChunk,
            HasRockPotential = hasRockPotential,
        };
    }

    private static ArrayMesh CreateChunkMesh(BuiltChunkData data)
    {
        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = data.Vertices;
        arrays[(int)Mesh.ArrayType.Normal] = data.Normals;
        arrays[(int)Mesh.ArrayType.Index] = data.Indices;
        if (data.Custom0 is not null && data.Custom1 is not null)
        {
            arrays[(int)Mesh.ArrayType.Custom0] = data.Custom0;
            arrays[(int)Mesh.ArrayType.Custom1] = data.Custom1;
        }
        if (data.Uv is not null)
            arrays[(int)Mesh.ArrayType.TexUV] = data.Uv;
        if (data.GeographicUv is not null)
            arrays[(int)Mesh.ArrayType.TexUV2] = data.GeographicUv;

        var mesh = new ArrayMesh();
        if (data.IsMorph)
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, flags: MorphVertexFormat);
        else
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }

    private ArrayMesh BuildGridMesh(
        double originEast, double originNorth, int sizeMeters, int stepMeters)
        => BuildGridMesh(originEast, originNorth, sizeMeters, stepMeters, out _);

    private ArrayMesh BuildGridMesh(
        double originEast, double originNorth, int sizeMeters, int stepMeters,
        out bool hasRockPotential)
    {
        int lod = stepMeters <= 25 ? 0 : stepMeters <= 50 ? 1 : stepMeters <= 100 ? 2 : 3;
        BuiltChunkData data = BuildChunkData(Vector2I.Zero, lod, originEast, originNorth, sizeMeters, stepMeters);
        hasRockPotential = data.HasRockPotential;
        ArrayMesh mesh = CreateChunkMesh(data);
        ReturnChunkBuffers(data);
        return mesh;
    }

    private const int GlobeEdgeStep = 25;
    private const int GlobeSampleSide = ChunkSizeMeters / GlobeEdgeStep + 3;

    private ArrayMesh BuildGlobeGrid(GlobeRender globe, double east, double north, int size, int step)
        => BuildGlobeGrid(globe, east, north, size, step, out _);

    private ArrayMesh BuildGlobeGrid(GlobeRender globe, double east, double north, int size, int step, out bool hasRockPotential)
    {
        int lod = step <= 25 ? 0 : step <= 50 ? 1 : step <= 100 ? 2 : 3;
        BuiltChunkData data = BuildGlobeGridData(globe, Vector2I.Zero, lod, east, north, size, step);
        hasRockPotential = data.HasRockPotential;
        ArrayMesh mesh = CreateChunkMesh(data);
        ReturnChunkBuffers(data);
        return mesh;
    }

    private BuiltChunkData BuildGlobeGridData(
        GlobeRender globe, Vector2I key, int lod, double east, double north, int size, int step,
        ChunkBuildScratch? scratch = null)
    {
        scratch ??= GetThreadScratch();
        int quads = size / step, side = quads + 1;
        double half = size / 2.0;
        bool chunkRockPotential = size != ChunkSizeMeters;
        var anchor = globe.UnitAt(east + half, north + half).Basis;
        List<Vector3> vertices = scratch.Vertices;
        List<Vector3> normals = scratch.Normals;
        List<float> custom0 = scratch.Custom0;
        List<float> custom1 = scratch.Custom1;
        List<Vector2> uv = scratch.Uv;
        List<Vector2>? geographicUv = GeographicTerrain is null ? null : scratch.GeographicUv;
        List<int> indices = scratch.Indices;
        vertices.Clear();
        normals.Clear();
        custom0.Clear();
        custom1.Clear();
        uv.Clear();
        geographicUv?.Clear();
        indices.Clear();

        (double mStart, double mEnd) = TerrainLodMath.NearMorphBand(lod);
        // Keep ChunkLiftMeters (+0.35 m) on all near LODs so LOD 3 at m = 1 sits cleanly
        // +0.35 m above Far Ring 0 across the 8.4..10.0 km overlap (zero z-fighting).
        ParentLevelGrid parent = BuildParentLevelGrid(
            east, north, size, step * 2, scratch, globe, anchor, liftMeters: ChunkLiftMeters);

        // The centre and the four normal probes reuse the padded regular lattice.
        // Mixed-LOD edge/fan samples keep their own coordinates and shoulder mode.
        int sampleSide = side + 2;
        (double Height, double Raw, bool Valid)[]? samples = null;
        if (size == ChunkSizeMeters)
        {
            int needed = sampleSide * sampleSide;
            if (scratch.GlobeSamples.Length < needed)
                scratch.GlobeSamples = new (double, double, bool)[needed];
            else
                Array.Clear(scratch.GlobeSamples, 0, needed);
            samples = scratch.GlobeSamples;
        }

        double Sample(int x, int z, int sampleStep, out double raw)
        {
            if (samples is null || sampleStep != step || x % step != 0 || z % step != 0)
                return ProfileHeight(east + x, north + z, sampleStep, out raw);

            ref var sample = ref samples[(z / step + 1) * sampleSide + x / step + 1];
            if (!sample.Valid)
            {
                sample.Height = ProfileHeight(east + x, north + z, sampleStep, out sample.Raw);
                sample.Valid = true;
            }
            raw = sample.Raw;
            return sample.Height;
        }

        int Add(int x, int z, int sampleStep, bool isBoundary)
        {
            double e = east + x, n = north + z;
            Vector2 lonLat = default;
            var surface = geographicUv is null ? globe.SurfaceAt(e, n) : globe.SurfaceAt(e, n, out lonLat);

            double height;
            Vector3 normal;
            if (!isBoundary && step >= 200)
            {
                height = SampleNearLevel(e, n, step, out normal) + ChunkLiftMeters;
            }
            else
            {
                double profiled = Sample(x, z, sampleStep, out double raw);
                height = MeshWaterHeight(e, n, profiled, raw) + ChunkLiftMeters;
                int nStep = isBoundary ? GlobeEdgeStep : Math.Min(sampleStep, 50);
                double dx = Sample(x - nStep, z, nStep, out _) -
                    Sample(x + nStep, z, nStep, out _);
                double dz = Sample(x, z + nStep, nStep, out _) -
                    Sample(x, z - nStep, nStep, out _);
                normal = new Vector3((float)dx, 2 * nStep, (float)dz).Normalized();
            }

            Vector3 finePos = GlobeRender.MeshPosition(anchor, surface, height);
            Vector3 fineNrm = GlobeRender.MeshNormal(anchor, surface, normal);
            if (!chunkRockPotential && (height >= RockChunkMinHeightMeters || normal.Y <= RockChunkMaxFlatNormalY))
                chunkRockPotential = true;
            Vector3 dPos = Vector3.Zero;
            Vector3 dNrm = Vector3.Zero;
            float vStart = 0.0f;
            float vEnd = 0.0f;

            // Keep LOD 0..2 perimeters at exact 25 m so adjacent chunks stay 0.000 mm watertight;
            // morph all interior vertices and all LOD 3 vertices (over 6.55..7.35 km -> Far Ring 0).
            if (!isBoundary || lod == 3)
            {
                parent.InterpolateGlobe(e, n, out Vector3 coarsePos, out Vector3 coarseNrm);
                dPos = coarsePos - finePos;
                dNrm = coarseNrm - fineNrm;
                vStart = -(float)mStart; // negative => Chebyshev box metric
                vEnd = (float)mEnd;
            }

            int index = vertices.Count;
            vertices.Add(finePos);
            normals.Add(fineNrm);
            custom0.Add(dPos.X); custom0.Add(dPos.Y); custom0.Add(dPos.Z); custom0.Add(vStart);
            custom1.Add(dNrm.X); custom1.Add(dNrm.Y); custom1.Add(dNrm.Z); custom1.Add(vEnd);
            uv.Add(new Vector2((float)(x - half), (float)(half - z)));
            geographicUv?.Add(lonLat);
            return index;
        }

        for (int z = 0; z <= quads; z++)
        for (int x = 0; x <= quads; x++)
        {
            bool boundary = x == 0 || z == 0 || x == quads || z == quads;
            Add(x * step, z * step, boundary ? GlobeEdgeStep : step, boundary);
        }

        void Triangle(int a, int b, int c)
        {
            indices.Add(a);
            indices.Add(b);
            indices.Add(c);
        }

        // Only boundary quads fan out. Their perimeter always uses the same
        // positions, heights and normals, even while the adjacent chunk re-LODs.
        void Edge(int centre, int a, int b, int x, int z, int dx, int dz, bool split)
        {
            if (split)
            {
                for (int t = GlobeEdgeStep; t < step; t += GlobeEdgeStep)
                {
                    int extra = Add(x + t * dx, z + t * dz, GlobeEdgeStep, isBoundary: true);
                    Triangle(centre, a, extra);
                    a = extra;
                }
            }
            Triangle(centre, a, b);
        }

        for (int z = 0; z < quads; z++)
        for (int x = 0; x < quads; x++)
        {
            int a = z * side + x, b = a + 1, c = a + side, d = c + 1;
            if (step == GlobeEdgeStep || (x > 0 && z > 0 && x < quads - 1 && z < quads - 1))
            {
                Triangle(a, c, b);
                Triangle(b, c, d);
                continue;
            }
            int e = x * step, n = z * step;
            int centre = Add(e + step / 2, n + step / 2, step, isBoundary: false);
            Edge(centre, a, c, e, n, 0, 1, x == 0);
            Edge(centre, c, d, e, n + step, 1, 0, z == quads - 1);
            Edge(centre, d, b, e + step, n + step, 0, -1, x == quads - 1);
            Edge(centre, b, a, e + step, n, -1, 0, z == 0);
        }

        bool wantGeoUv = geographicUv is not null;
        ChunkBufferSet buffers = RentChunkBuffers(
            lod, size == ChunkSizeMeters, vertices.Count, indices.Count,
            needMorph: true, needUv: true, needGeoUv: wantGeoUv);
        vertices.CopyTo(buffers.Vertices, 0);
        normals.CopyTo(buffers.Normals, 0);
        indices.CopyTo(buffers.Indices, 0);
        custom0.CopyTo(buffers.Custom0!, 0);
        custom1.CopyTo(buffers.Custom1!, 0);
        uv.CopyTo(buffers.Uv!, 0);
        if (wantGeoUv)
            geographicUv!.CopyTo(buffers.GeographicUv!, 0);

        return new BuiltChunkData
        {
            Key = key,
            Lod = lod,
            Buffers = buffers,
            IsMorph = true,
            HasRockPotential = chunkRockPotential,
        };
    }

    internal bool ReportGlobeChunkPlacement()
    {
        if (Globe is not { } globe)
            throw new InvalidOperationException("Globe chunk report requires --globe.");
        Vector2I key = ChunkCenter(_focus);
        int size = ChunkSizeMeters, half = size / 2;
        double east = key.X * size - _mapHalfMeters, north = key.Y * size - _mapHalfMeters;
        bool pass = true;
        double maxUvGap = 0;
        int uvPairs = 0;
        for (int lod = 0; lod < 4; lod++)
        {
            int a = GlobeEdgeStep << lod, b = GlobeEdgeStep << Math.Min(3, lod + 1);
            double max = 0, total = 0;
            int count = 0;
            foreach (bool eastEdge in new[] { true, false })
            {
                var left = Edge(east, north, a, eastEdge, half);
                var right = Edge(east + (eastEdge ? size : 0),
                    north + (eastEdge ? 0 : size), b, eastEdge, -half);
                for (int t = -half; t <= half; t += GlobeEdgeStep)
                {
                    var l = left[t];
                    var r = right[t];
                    float gap = l.Position.DistanceTo(r.Position);
                    max = Math.Max(max, gap);
                    total += gap;
                    count++;
                    if (GeographicTerrain is not null)
                    {
                        maxUvGap = Math.Max(maxUvGap, l.GeographicUv.DistanceTo(r.GeographicUv));
                        uvPairs++;
                    }
                }
            }
            GD.Print(FormattableString.Invariant(
                $"[globe-terrain-check] {a}/{b}m indexed chunk edges max/mean={max * 1000:F3}/{total / count * 1000:F3}mm (n={count})"));
            pass &= max <= 0.002;
        }
        if (GeographicTerrain is not null)
        {
            GD.Print(FormattableString.Invariant(
                $"[globe-terrain-check] geodetic imagery UV max gap={maxUvGap:G}deg (n={uvPairs})"));
            pass &= maxUvGap == 0;
        }
        double focusEast = _focus.X, focusNorth = -_focus.Z;
        double ground = _map.HeightAt(focusEast, focusNorth);
        GD.Print(FormattableString.Invariant($"[globe-terrain-check] ground={ground:F3}m MSL"));
        pass &= _farTerrain?.ReportGlobeOverlap(ChunkHeight) == true;
        if (_waterwayData is { } water)
            GlobeCheck.MeasureWaterTileEdges(globe, water, focusEast, focusNorth);
        return GlobeCheck.MeasureMeshProjection(globe, focusEast, focusNorth, ground) && pass;

        float? ChunkHeight(double e, double n)
        {
            Vector2I cell = ChunkCenter(new Vector3((float)e, 0, (float)-n));
            if (!_chunks.TryGetValue(cell, out Chunk? chunk) || chunk.Node.Mesh is not ArrayMesh mesh)
                return null;
            var p = new Vector2((float)(e - (cell.X * size - _mapHalfMeters + half)),
                (float)((cell.Y * size - _mapHalfMeters + half) - n));
            using var arrays = mesh.SurfaceGetArrays(0);
            var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var uv = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            var indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            float[]? c0 = arrays[(int)Mesh.ArrayType.Custom0].VariantType == Variant.Type.PackedFloat32Array
                ? arrays[(int)Mesh.ArrayType.Custom0].AsFloat32Array() : null;
            float[]? c1 = arrays[(int)Mesh.ArrayType.Custom1].VariantType == Variant.Type.PackedFloat32Array
                ? arrays[(int)Mesh.ArrayType.Custom1].AsFloat32Array() : null;
            double cEast = cell.X * size - _mapHalfMeters + half;
            double cNorth = cell.Y * size - _mapHalfMeters + half;
            Vector3 Morphed(int idx)
            {
                if (c0 is null || c1 is null) return vertices[idx];
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(
                    (cEast + uv[idx].X) - focusEast, (cNorth - uv[idx].Y) - focusNorth,
                    c0[o + 3], c1[o + 3]);
                return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
            }
            for (int i = 0; i < indices.Length; i += 3)
            {
                int a = indices[i], b = indices[i + 1], c = indices[i + 2];
                Vector2 ab = uv[b] - uv[a], ac = uv[c] - uv[a], ap = p - uv[a];
                float wB = ap.Cross(ac) / ab.Cross(ac), wC = ab.Cross(ap) / ab.Cross(ac);
                if (wB >= -1e-5f && wC >= -1e-5f && wB + wC <= 1.00001f)
                {
                    Vector3 va = Morphed(a), vb = Morphed(b), vc = Morphed(c);
                    return (chunk.Node.GlobalTransform * (va + (vb - va) * wB + (vc - va) * wC)).Y;
                }
            }
            return null;
        }

        Dictionary<int, (Vector3 Position, Vector2 GeographicUv)> Edge(
            double e, double n, int step, bool eastEdge, int side)
        {
            using var mesh = BuildGlobeGrid(globe, e, n, size, step);
            using var surface = mesh.SurfaceGetArrays(0);
            var positions = surface[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var offsets = surface[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            var geographic = GeographicTerrain is null ? null : surface[(int)Mesh.ArrayType.TexUV2].AsVector2Array();
            var indices = surface[(int)Mesh.ArrayType.Index].AsInt32Array();
            Transform3D transform = globe.MeshTransform(globe.UnitAt(e + half, n + half).Basis);
            var points = new Dictionary<int, (Vector3, Vector2)>();
            for (int i = 0; i < indices.Length; i++)
            {
                int j = indices[i], k = indices[i % 3 == 2 ? i - 2 : i + 1];
                float a = eastEdge ? offsets[j].X : -offsets[j].Y;
                float b = eastEdge ? offsets[k].X : -offsets[k].Y;
                if (a != side || b != side)
                    continue;
                int t = (int)(eastEdge ? offsets[j].Y : offsets[j].X);
                int u = (int)(eastEdge ? offsets[k].Y : offsets[k].X);
                if (Math.Abs(t - u) != GlobeEdgeStep)
                    throw new InvalidOperationException("Unexpected globe boundary segment length.");
                points[t] = (transform * positions[j], geographic?[j] ?? default);
                points[u] = (transform * positions[k], geographic?[k] ?? default);
            }
            return points;
        }
    }

    private double GridVertexHeight(double east, double north, int step)
    {
        double height = ProfileHeight(east, north, step, out double raw);
        return MeshWaterHeight(east, north, height, raw);
    }

    private double MeshWaterHeight(double east, double north, double height, double raw)
    {
        // Sink the sea floor below the plane to avoid z-fighting. Deepening a
        // river bed must not turn it or adjacent land into a sea-level depression.
        double seaHeight = _profiledTerrain?.Waterways?.Covers(east, north) == true ? raw : height;
        bool water = _profiledTerrain?.Waterways?.IsInland(east, north) == true
            ? _waterMask?.ClassAt(east, north) == WaterClass.Water
            : _waterMask?.IsWater(east, north, seaHeight) ?? seaHeight <= 0.5;
        return water ? -10.0 : height;
    }

    /// <summary>
    /// Height from the composed map. Near/carved meshes get the narrow river-bank
    /// shoulder; coarse rows (step 0) sample without it so far terrain stays cheap.
    /// </summary>
    private double ProfileHeight(double east, double north, int stepMeters, out double raw)
    {
        if (_profiledTerrain is not null)
        {
            return _profiledTerrain.HeightAt(
                east, north,
                stepMeters > 0 && stepMeters <= 100 ? WaterwayData.MaxBankShoulder : -1,
                out raw);
        }

        return raw = _map.HeightAt(east, north);
    }

    private (ShaderMaterial Rock, ShaderMaterial Lowland) CreateMaterials(ITerrainSource map, string directory)
    {
        var rockShader = GD.Load<Shader>(EnableRockShader
            ? "res://assets/shaders/terrain.gdshader"
            : "res://assets/shaders/terrain_lowland.gdshader");
        var lowlandShader = GD.Load<Shader>("res://assets/shaders/terrain_lowland.gdshader");
        var rockMaterial = new ShaderMaterial { Shader = rockShader };
        var lowlandMaterial = new ShaderMaterial { Shader = lowlandShader };
        void SetBoth(StringName name, Variant value)
        {
            rockMaterial.SetShaderParameter(name, value);
            lowlandMaterial.SetShaderParameter(name, value);
        }

        SetBoth("lod_debug", _lodDebug);

        Texture2D? ortho = GeographicTerrain is null ? LoadTexture($"{directory}/{map.Meta.OrthoFile}") : null;
        Texture2D? landcover = GeographicTerrain is null ? LoadTexture($"{directory}/{map.Meta.LandcoverFile}") : null;
        SetBoth("geo_photo", GeographicTerrain is not null);
        _orthoTexture = ortho;
        if (ortho is not null)
        {
            SetBoth("ortho_tex", ortho);
        }

        if (landcover is not null)
        {
            SetBoth("landcover_tex", landcover);
        }

        // Far forest canopy (spec 0017): the forest bundle writes a mask over the
        // same map rect as the landcover. Absent bundle = canopy stays disabled.
        // Under --globe, an optional east canopy page extends coverage beyond +2,000 km
        // without changing the flat bundle or flat VRAM budget (absent = off).
        string canopyPath = $"{directory}/forests/canopy.png.bin";
        Texture2D? canopy = EnableForestCanopy && FileAccess.FileExists(canopyPath)
            ? LoadTexture(canopyPath) : null;
        if (canopy is not null)
        {
            SetBoth("canopy_tex", canopy);
            SetBoth("canopy_enabled", 1.0f);
            SetBoth("canopy_height_m", 22.0f);
            GD.Print($"Terrain: forest canopy loaded from {directory}/forests");

            string manifestPath = $"{directory}/forests/manifest.json";
            if (Globe is not null && FileAccess.FileExists(manifestPath))
            {
                ForestCanopyManifest canopyManifest = ForestCanopyManifest.Parse(
                    FileAccess.GetFileAsString(manifestPath));
                if (canopyManifest.ShouldLoadEast(isGlobe: true)
                    && canopyManifest.CanopyEastRect is { } eastRect)
                {
                    Texture2D? canopyEast = LoadTexture(
                        $"{directory}/forests/{canopyManifest.CanopyEastFile}");
                    if (canopyEast is not null)
                    {
                        _canopyEastRect = eastRect;
                        SetBoth("canopy_east_tex", canopyEast);
                        SetBoth("canopy_east_enabled", 1.0f);
                        ApplyCanopyEastRect(rockMaterial);
                        ApplyCanopyEastRect(lowlandMaterial);
                        GD.Print($"Terrain: east forest canopy loaded from {directory}/forests/{canopyManifest.CanopyEastFile}");
                    }
                }
            }
        }

        Vector4 rect = MapRect();
        SetBoth("map_rect", rect);
        ApplyRockOriginWrap(rockMaterial);
        ApplyRockTextures(rockMaterial);
        ApplyGroundDetailOriginWrap(rockMaterial);
        ApplyGroundDetailOriginWrap(lowlandMaterial);
        if (EnableGroundDetail)
        {
            ApplyGroundDetailTextures(rockMaterial);
            ApplyGroundDetailTextures(lowlandMaterial);
        }
        ApplyWaterMask(rockMaterial);
        ApplyWaterMask(lowlandMaterial);
        return (rockMaterial, lowlandMaterial);
    }

    private static (Texture2DArray? Albedo, Texture2DArray? Normal) GetOrLoadGroundDetailArrays()
    {
        if (DisplayServer.GetName() == "headless")
            return (null, null);
        if (_groundDetailLoadAttempted)
            return (_cachedGroundDetailAlbedo, _cachedGroundDetailNormal);
        _groundDetailLoadAttempted = true;

        var albedoLayers = new Godot.Collections.Array<Image>();
        var normalLayers = new Godot.Collections.Array<Image>();
        var ownedImages = new List<Image>(GroundDetailSliceNames.Length * 2);
        try
        {
            foreach (string sliceName in GroundDetailSliceNames)
            {
                string albedoPath = $"res://assets/terrain/detail/ground_detail_{sliceName}.png";
                string normalPath = $"res://assets/terrain/detail/ground_detail_{sliceName}_normal.png";
                Texture2D? albTex = GD.Load<Texture2D>(albedoPath);
                Texture2D? nrmTex = GD.Load<Texture2D>(normalPath);
                if (albTex is null || nrmTex is null)
                {
                    GD.PushWarning($"Terrain: ground detail texture missing ({albedoPath} / {normalPath}); falling back to legacy noise.");
                    return (null, null);
                }

                Image? albImg = albTex.GetImage();
                Image? nrmImg = nrmTex.GetImage();
                if (albImg is null || nrmImg is null)
                {
                    GD.PushWarning($"Terrain: failed to read image data for ground detail slice '{sliceName}'.");
                    return (null, null);
                }
                ownedImages.Add(albImg);
                ownedImages.Add(nrmImg);

                if (albImg.IsCompressed())
                    albImg.Decompress();
                if (albImg.GetFormat() != Image.Format.Rgba8)
                    albImg.Convert(Image.Format.Rgba8);
                if (!albImg.HasMipmaps())
                    albImg.GenerateMipmaps();

                if (nrmImg.IsCompressed())
                    nrmImg.Decompress();
                if (nrmImg.GetFormat() != Image.Format.Rgba8)
                    nrmImg.Convert(Image.Format.Rgba8);
                if (!nrmImg.HasMipmaps())
                    nrmImg.GenerateMipmaps();

                albedoLayers.Add(albImg);
                normalLayers.Add(nrmImg);
            }

            var albedoArr = new Texture2DArray();
            Error albErr = albedoArr.CreateFromImages(albedoLayers);
            if (albErr != Error.Ok)
            {
                GD.PushWarning($"Terrain: failed to create ground detail albedo Texture2DArray ({albErr}).");
                albedoArr.Dispose();
                return (null, null);
            }

            var normalArr = new Texture2DArray();
            Error nrmErr = normalArr.CreateFromImages(normalLayers);
            if (nrmErr != Error.Ok)
            {
                GD.PushWarning($"Terrain: failed to create ground detail normal Texture2DArray ({nrmErr}).");
                albedoArr.Dispose();
                normalArr.Dispose();
                return (null, null);
            }

            _cachedGroundDetailAlbedo = albedoArr;
            _cachedGroundDetailNormal = normalArr;
            GD.Print($"Terrain: loaded {GroundDetailSliceNames.Length}-biome ground micro-detail atlas (Texture2DArray)");
            return (_cachedGroundDetailAlbedo, _cachedGroundDetailNormal);
        }
        finally
        {
            foreach (Image img in ownedImages)
                img.Dispose();
        }
    }

    private static void ApplyGroundDetailTextures(ShaderMaterial material)
    {
        (Texture2DArray? albedoArr, Texture2DArray? normalArr) = GetOrLoadGroundDetailArrays();
        if (albedoArr is null || normalArr is null)
            return;
        material.SetShaderParameter("ground_detail_albedo_arr", albedoArr);
        material.SetShaderParameter("ground_detail_normal_arr", normalArr);
        material.SetShaderParameter("ground_detail_enabled", 1.0f);
    }

    private void ApplyGroundDetailOriginWrap(ShaderMaterial material)
    {
        // Exact common period (10,240 m) for both the 32 m near octave (10240/32 = 320)
        // and the 36.87 deg (3-4-5) rotated 136.533 m mid octave (10240/(10240/75) = 75 -> (60,45) exact integer UV wrap),
        // keeping float32 ULP < 1 mm across every floating-origin rebase.
        const double period = 10240.0;
        double oe = _renderOrigin?.East ?? 0.0;
        double on = -(_renderOrigin?.North ?? 0.0);
        double we = oe - Math.Floor(oe / period) * period;
        double wn = on - Math.Floor(on / period) * period;
        material.SetShaderParameter("ground_detail_origin_wrap", new Vector2((float)we, (float)wn));
    }

    private static void ApplyRockTextures(ShaderMaterial material)
    {
        if (DisplayServer.GetName() == "headless")
            return;
        var cliffDetail = GD.Load<Texture2D>("res://assets/terrain/rock/rock_cliff_detail.png");
        var cliffNormal = GD.Load<Texture2D>("res://assets/terrain/rock/rock_cliff_normal.png");
        var screeDetail = GD.Load<Texture2D>("res://assets/terrain/rock/rock_scree_detail.png");
        var screeNormal = GD.Load<Texture2D>("res://assets/terrain/rock/rock_scree_normal.png");
        if (cliffDetail is null || cliffNormal is null || screeDetail is null || screeNormal is null)
            return;
        material.SetShaderParameter("rock_cliff_detail_tex", cliffDetail);
        material.SetShaderParameter("rock_cliff_normal_tex", cliffNormal);
        material.SetShaderParameter("rock_scree_detail_tex", screeDetail);
        material.SetShaderParameter("rock_scree_normal_tex", screeNormal);
        material.SetShaderParameter("rock_textures_enabled", 1.0f);
    }

    private void ApplyRockOriginWrap(ShaderMaterial material)
    {
        const double period = 4096.0;
        double oe = _renderOrigin?.East ?? 0.0;
        double on = -(_renderOrigin?.North ?? 0.0);
        double we = oe - Math.Floor(oe / period) * period;
        double wn = on - Math.Floor(on / period) * period;
        material.SetShaderParameter("rock_origin_wrap", new Vector2((float)we, (float)wn));
    }

    /// <summary>Water material shared by the pack surfaces and the legacy ribbons.</summary>
    public ShaderMaterial? WaterMaterial => _riverMaterial;

    private ShaderMaterial CreateWaterMaterial()
    {
        var material = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/river.gdshader"),
        };
        (Texture2D fine, Texture2D broad) = WaterNormals.Get();
        material.SetShaderParameter("normal_a", fine);
        material.SetShaderParameter("normal_b", broad);
        ApplyWaterEnvironment(material);
        ApplyWaterOrtho(material);
        ApplyRiverOrigin(material);
        if (_hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.Enabled)
        {
            _volumetricCloudShadow.ApplyTo(material);
        }
        return material;
    }

    private static void ApplyWaterNormals(ShaderMaterial material)
    {
        (Texture2D fine, Texture2D broad) = WaterNormals.Get();
        material.SetShaderParameter("normal_a", fine);
        material.SetShaderParameter("normal_b", broad);
    }

    private void ApplyWaterEnvironment(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamLodDebug, _lodDebug == 1);
        ApplyWaterLighting(material);
        double rad = _windFromDegrees * Math.PI / 180.0;
        // Meteorological "from" direction -> world XZ direction the air moves to.
        material.SetShaderParameter(ParamWindDir, new Vector2(
            (float)-Math.Sin(rad), (float)Math.Cos(rad)));
        material.SetShaderParameter(ParamWindSpeed, (float)_windSpeedMs);
    }

    private void ApplyWaterOrtho(ShaderMaterial material)
    {
        if (_orthoTexture is null)
        {
            material.SetShaderParameter("ortho_enabled", 0.0f);
            return;
        }

        material.SetShaderParameter("ortho_tex", _orthoTexture);
        material.SetShaderParameter("ortho_rect", MapRect());
        material.SetShaderParameter("ortho_enabled", 1.0f);
    }

    /// <summary>
    /// Returns the finest ortho texture covering the home airfield together with its static
    /// theatre ENU rect (east, -north, width, height) so <c>airfield.gdshader</c> can match
    /// the surrounding terrain pixels across the graded 22 m shoulder independently of
    /// floating-origin rebases.
    /// </summary>
    internal (Texture2D? Texture, Vector4 Rect)? GetAirfieldOrtho()
    {
        Inset? best = null;
        foreach (Inset inset in _insets)
        {
            TerrainLayer layer = inset.Layer;
            double half = layer.Map.HalfExtent;
            if (Math.Abs(Airfield.East - layer.OffsetEast) <= half
                && Math.Abs(Airfield.North - layer.OffsetNorth) <= half
                && (best is null || half < best.Layer.Map.HalfExtent))
            {
                best = inset;
            }
        }

        if (best is not null)
        {
            TerrainLayer layer = best.Layer;
            float half = (float)layer.Map.HalfExtent;
            return (best.Texture, new Vector4(
                (float)layer.OffsetEast - half,
                -(float)layer.OffsetNorth - half,
                2.0f * half,
                2.0f * half));
        }

        if (_orthoTexture is not null)
        {
            float half = (float)(GeographicTerrain is null ? _mapHalfMeters : _map.Meta.HalfExtentMeters);
            return (_orthoTexture, new Vector4(-half, -half, 2.0f * half, 2.0f * half));
        }

        return null;
    }

    private void ApplyRiverOrigin(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamRiverRenderOrigin, new Vector2(
            (float)(_renderOrigin?.East ?? 0), (float)-(_renderOrigin?.North ?? 0)));
    }

    /// <summary>
    /// Matches the water shading to the scene sky and sun (called by the game after
    /// the environment is built).
    /// </summary>
    public void SetSkyAndSun(
        Vector3 sunDirection, Color sunColour, float sunEnergy,
        Color skyTop, Color skyHorizon,
        Color? skySolarHorizon = null, Color? skyAntiSolarHorizon = null,
        Color? fogLightColor = null, float lowSunWeight = 0.0f, float fogSkyAffect = 0.30f,
        float overcastWeight = 0.0f)
    {
        Vector3 nextDir = sunDirection.Normalized();
        Color nextSolarHorizon = skySolarHorizon ?? skyHorizon;
        Color nextAntiSolarHorizon = skyAntiSolarHorizon ?? skyHorizon;
        Color nextFogLightColor = fogLightColor ?? skyHorizon;
        float nextFogSkyAffect = Globe?.ShowHorizon == true ? 0.0f : fogSkyAffect;

        if (_hasAppliedSkyAndSun
            && (_sunDirection - nextDir).LengthSquared() < 1e-7f
            && ColorApproxEqual(_sunColour, sunColour)
            && MathF.Abs(_sunEnergy - sunEnergy) < 1e-4f
            && ColorApproxEqual(_skyTop, skyTop)
            && ColorApproxEqual(_skyHorizon, skyHorizon)
            && ColorApproxEqual(_skySolarHorizon, nextSolarHorizon)
            && ColorApproxEqual(_skyAntiSolarHorizon, nextAntiSolarHorizon)
            && ColorApproxEqual(_fogLightColor, nextFogLightColor)
            && MathF.Abs(_lowSunWeight - lowSunWeight) < 1e-4f
            && MathF.Abs(_fogSkyAffect - nextFogSkyAffect) < 1e-4f
            && MathF.Abs(_overcastWeight - overcastWeight) < 1e-4f)
        {
            return;
        }

        _hasAppliedSkyAndSun = true;
        _sunDirection = nextDir;
        _sunColour = sunColour;
        _sunEnergy = sunEnergy;
        _skyTop = skyTop;
        _skyHorizon = skyHorizon;
        _skySolarHorizon = nextSolarHorizon;
        _skyAntiSolarHorizon = nextAntiSolarHorizon;
        _fogLightColor = nextFogLightColor;
        _lowSunWeight = lowSunWeight;
        _overcastWeight = overcastWeight;
        _fogSkyAffect = nextFogSkyAffect;
        if (_riverMaterial is not null)
            ApplyWaterEnvironment(_riverMaterial);
        if (_farWater is not null)
        {
            ApplyWaterLighting(_material);
            ApplyWaterLighting(_lowlandMaterial);
        }
        if (_seaMaterial is not null)
            ApplyWaterEnvironment(_seaMaterial);
        UpdateWaterNightAndWeather();
    }

    private static bool ColorApproxEqual(Color a, Color b) =>
        MathF.Abs(a.R - b.R) < 1e-4f
        && MathF.Abs(a.G - b.G) < 1e-4f
        && MathF.Abs(a.B - b.B) < 1e-4f
        && MathF.Abs(a.A - b.A) < 1e-4f;

    /// <summary>Synchronizes live depth-fog uniforms on the curved sea shader with <see cref="ViewRangeController"/>.</summary>
    public void SetSeaFogParameters(
        double fogBeginMeters,
        double fogEndMeters,
        float fogCurve,
        double fogDensity,
        float fogSkyAffect,
        float fogAerialPerspective)
    {
        _fogBegin = (float)fogBeginMeters;
        _fogEnd = (float)fogEndMeters;
        _fogCurve = fogCurve;
        _fogDensity = (float)fogDensity;
        _fogSkyAffect = Globe?.ShowHorizon == true ? 0.0f : fogSkyAffect;
        _fogAerialPerspective = fogAerialPerspective;
        if (_seaMaterial is not null)
        {
            ApplySeaFogUniforms(_seaMaterial);
        }
    }

    /// <summary>
    /// Binds the half-res volumetric cloud radiance/transmittance buffer (<c>PreTransparent</c>)
    /// onto the transparent sea plane (<c>water_plane.gdshader</c>) so clouds in front of the
    /// ocean (in-cloud, low storm fronts, and above-cloud sea of clouds over water) are never
    /// overwritten by the transparent water pass.
    /// </summary>
    public void SetVolumetricCloudBuffer(Texture2D? cloudTex, bool active)
    {
        bool enable = active && cloudTex is not null;
        if (_volumetricCloudActive == enable && ReferenceEquals(_volumetricCloudTex, cloudTex))
        {
            return;
        }

        _volumetricCloudTex = cloudTex;
        _volumetricCloudActive = enable;
        if (_seaMaterial is not null)
        {
            ApplySeaVolumetricCloudUniforms(_seaMaterial);
        }
    }

    /// <summary>
    /// Binds the synchronized 2D GPU cloud shadow map (<c>512×512</c> R8) across terrain
    /// (rock + lowland), open sea, and river materials with dirty-checking and zero heap allocations.
    /// </summary>
    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.IsEffectivelyEqual(in binding))
        {
            return;
        }

        _volumetricCloudShadow = binding;
        _hasAppliedVolumetricCloudShadow = true;
        binding.ApplyTo(_material);
        binding.ApplyTo(_lowlandMaterial);
        binding.ApplyTo(_seaMaterial);
        binding.ApplyTo(_riverMaterial);
    }

    private void ApplySeaVolumetricCloudUniforms(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamCloudVolEnabled, _volumetricCloudActive ? 1.0f : 0.0f);
        if (_volumetricCloudActive && _volumetricCloudTex is not null)
        {
            material.SetShaderParameter(ParamCloudVolTex, _volumetricCloudTex);
        }
    }

    private void ApplySeaFogUniforms(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamFogBegin, _fogBegin);
        material.SetShaderParameter(ParamFogEnd, _fogEnd);
        material.SetShaderParameter(ParamFogCurve, _fogCurve);
        material.SetShaderParameter(ParamFogDensity, _fogDensity);
        material.SetShaderParameter(ParamFogSkyAffect, _fogSkyAffect);
        material.SetShaderParameter(ParamFogAerialPerspective, _fogAerialPerspective);
    }

    private void ApplyWaterLighting(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamSunDirection, _sunDirection);
        material.SetShaderParameter(ParamSunColor, _sunColour);
        material.SetShaderParameter(ParamSunEnergy, _sunEnergy);
        material.SetShaderParameter(ParamSkyTop, _skyTop);
        material.SetShaderParameter(ParamSkyHorizon, _skyHorizon);
        if (material == _seaMaterial)
        {
            material.SetShaderParameter(ParamSkySolarHorizon, _skySolarHorizon);
            material.SetShaderParameter(ParamSkyAntiSolarHorizon, _skyAntiSolarHorizon);
            material.SetShaderParameter(ParamFogLightColor, _fogLightColor);
            material.SetShaderParameter(ParamLowSunWeight, _lowSunWeight);
            material.SetShaderParameter(ParamOvercastWeight, _overcastWeight);
            material.SetShaderParameter(ParamGlobeOuterM, (float)_outerViewMeters);
            ApplySeaFogUniforms(material);
        }
    }

    /// <summary>Surface wind for wind-driven lake and sea ripples (visual only).</summary>
    public void SetWind(double speedMetresPerSecond, double fromDirectionDegrees)
    {
        _windSpeedMs = Math.Max(0.0, speedMetresPerSecond);
        _windFromDegrees = fromDirectionDegrees;
        if (_riverMaterial is not null)
            ApplyWaterEnvironment(_riverMaterial);
        if (_seaMaterial is not null)
            ApplyWaterEnvironment(_seaMaterial);
        UpdateWaterNightAndWeather();
    }

    /// <summary>
    /// Updates sun-projected, wind-drifted cumulus cloud shadow uniforms across terrain
    /// (rock + lowland) and sea materials using cached <see cref="StringName"/> bindings
    /// with dirty-checking and zero managed heap allocations.
    /// </summary>
    public void SetCloudShadows(
        float cloudCoverage,
        float sunElevationDeg,
        Vector3 sunDirection,
        float windSpeedMs,
        float windDirDeg,
        float cloudBaseM,
        double elapsedTimeSec,
        bool force = false)
    {
        _cloudShadowCoverage = cloudCoverage;
        _cloudShadowSunElevDeg = sunElevationDeg;
        _cloudShadowSunDir = sunDirection;
        _cloudShadowWindSpeedMs = windSpeedMs;
        _cloudShadowWindDirDeg = windDirDeg;
        _cloudShadowBaseM = cloudBaseM;
        _cloudShadowElapsedSec = elapsedTimeSec;
        _hasCloudShadowInput = true;
        ApplyCloudShadows(force);
    }

    private void ApplyCloudShadows(bool force = false)
    {
        if (!_hasCloudShadowInput
            || (_material is null && _lowlandMaterial is null && _seaMaterial is null))
        {
            return;
        }

        double originEast = _renderOrigin?.East ?? 0.0;
        double originNorth = _renderOrigin?.North ?? 0.0;

        CloudShadowModel.CloudShadowParams next = CloudShadowModel.Compute(
            _cloudShadowCoverage,
            _cloudShadowSunElevDeg,
            _cloudShadowSunDir.X,
            _cloudShadowSunDir.Y,
            _cloudShadowSunDir.Z,
            _cloudShadowWindSpeedMs,
            _cloudShadowWindDirDeg,
            _cloudShadowBaseM,
            _cloudShadowElapsedSec,
            originEast,
            originNorth);

        if (!next.Active)
        {
            if (!force && _cloudShadowsWereInactive)
            {
                return;
            }

            _cloudShadowsWereInactive = true;
            _lastCloudShadowParams = default;
            ResetCloudShadowsOnMaterials();
            return;
        }

        if (!force
            && !_cloudShadowsWereInactive
            && MathF.Abs(next.Strength - _lastCloudShadowParams.Strength) < 1e-4f
            && MathF.Abs(next.Coverage - _lastCloudShadowParams.Coverage) < 1e-4f
            && MathF.Abs(next.Softness - _lastCloudShadowParams.Softness) < 1e-4f
            && MathF.Abs(next.OffsetX - _lastCloudShadowParams.OffsetX) < 0.25f
            && MathF.Abs(next.OffsetZ - _lastCloudShadowParams.OffsetZ) < 0.25f)
        {
            return;
        }

        _cloudShadowsWereInactive = false;
        _lastCloudShadowParams = next;
        Vector2 offset = new(next.OffsetX, next.OffsetZ);
        if (_material is not null)
            ApplyCloudShadowsToMaterial(_material, in next, offset);
        if (_lowlandMaterial is not null)
            ApplyCloudShadowsToMaterial(_lowlandMaterial, in next, offset);
        if (_seaMaterial is not null)
            ApplyCloudShadowsToMaterial(_seaMaterial, in next, offset);
    }

    private static void ApplyCloudShadowsToMaterial(
        ShaderMaterial material,
        in CloudShadowModel.CloudShadowParams p,
        Vector2 offset)
    {
        material.SetShaderParameter(ParamCloudShadowStrength, p.Strength);
        material.SetShaderParameter(ParamCloudShadowCoverage, p.Coverage);
        material.SetShaderParameter(ParamCloudShadowSoftness, p.Softness);
        material.SetShaderParameter(ParamCloudShadowOffset, offset);
    }

    private void ResetCloudShadowsOnMaterials()
    {
        if (_material is not null)
            _material.SetShaderParameter(ParamCloudShadowStrength, 0.0f);
        if (_lowlandMaterial is not null)
            _lowlandMaterial.SetShaderParameter(ParamCloudShadowStrength, 0.0f);
        if (_seaMaterial is not null)
            _seaMaterial.SetShaderParameter(ParamCloudShadowStrength, 0.0f);
    }

    private void UpdateWaterNightAndWeather(bool force = false)
    {
        if (_seaMaterial is null && _riverMaterial is null)
        {
            return;
        }

        PrecipitationController.PrecipitationSnapshot precip = PrecipitationController.Current;
        int atmoRev = SkyAtmosphereModel.CurrentRevision;
        bool precipActive = precip.Active
            && (precip.RainIntensity > WaterWeatherAndNightModel.RainActiveThreshold
                || precip.LightningFlash > WaterWeatherAndNightModel.LightningActiveThreshold);

        if (!force
            && _waterWeatherWasInactive
            && !precipActive
            && _lastWaterAtmoRevision == atmoRev
            && _windSpeedMs < WaterWeatherAndNightModel.StormWindStartMs
            && _windSpeedMs == _lastWaterWindSpeed)
        {
            return;
        }

        SkyAtmosphereState atmo = SkyAtmosphereModel.Current;
        float rain = precip.Active ? precip.RainIntensity : 0.0f;
        float flash = MathF.Max(precip.Active ? precip.LightningFlash : 0.0f, atmo.LightningFlash);
        double timeSec = precip.Active ? precip.ElapsedTimeSec : 0.0;

        WaterWeatherAndNightModel.WaterWeatherNightSample sample = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: atmo.SunElevationDegrees,
            moonElevationDeg: atmo.MoonElevationDegrees,
            moonIllumination: atmo.MoonIllumination,
            rainIntensity: rain,
            lightningFlash: flash,
            windSpeedMs: (float)_windSpeedMs,
            overcastFactor: atmo.OvercastFactor,
            elapsedTimeSec: timeSec);

        bool atmoChanged = _lastWaterAtmoRevision != atmoRev;
        _lastWaterAtmoRevision = atmoRev;
        _lastWaterWindSpeed = _windSpeedMs;

        if (!sample.AnyActive)
        {
            if (_waterWeatherWasInactive)
            {
                return;
            }

            _waterWeatherWasInactive = true;
            _lastWaterSample = default;
            if (_seaMaterial is not null)
            {
                ResetWaterNightAndWeather(_seaMaterial);
            }
            if (_riverMaterial is not null)
            {
                ResetWaterNightAndWeather(_riverMaterial);
            }
            return;
        }

        if (!force && !_waterWeatherWasInactive && !atmoChanged && sample == _lastWaterSample)
        {
            return;
        }

        bool syncMoonDir = force || _waterWeatherWasInactive || atmoChanged;
        _waterWeatherWasInactive = false;
        _lastWaterSample = sample;

        Vector3 moonDir = default;
        float moonIllum = 0.0f;
        if (syncMoonDir)
        {
            (float mx, float my, float mz) = SkyAtmosphereModel.CurrentMoonDirection;
            moonDir = new Vector3(mx, my, mz);
            moonDir = moonDir.LengthSquared() > 1e-6f
                ? moonDir.Normalized()
                : new Vector3(0.350f, 0.410f, -0.842f);
            moonIllum = Math.Clamp(atmo.MoonIllumination, 0.0f, 1.0f);
        }

        if (_seaMaterial is not null)
        {
            ApplyWaterNightAndWeather(_seaMaterial, in sample, syncMoonDir, moonDir, moonIllum);
        }
        if (_riverMaterial is not null)
        {
            ApplyWaterNightAndWeather(_riverMaterial, in sample, syncMoonDir, moonDir, moonIllum);
        }
    }

    private static void ApplyWaterNightAndWeather(
        ShaderMaterial material,
        in WaterWeatherAndNightModel.WaterWeatherNightSample sample,
        bool syncMoonDir,
        Vector3 moonDir,
        float moonIllum)
    {
        if (syncMoonDir)
        {
            material.SetShaderParameter(ParamMoonDirection, moonDir);
            material.SetShaderParameter(ParamMoonIllumination, moonIllum);
            material.SetShaderParameter(ParamMoonColor, DefaultMoonWaterColor);
        }

        material.SetShaderParameter(ParamMoonGlintGain, sample.MoonGlintGain);
        material.SetShaderParameter(ParamRainDimpleStrength, sample.RainDimpleStrength);
        material.SetShaderParameter(ParamStormDarkening, sample.StormDarkening);
        material.SetShaderParameter(ParamLightningWaterFlash, sample.LightningFlashGain);
        material.SetShaderParameter(ParamRainRippleTime, sample.RippleTimeSec);
    }

    private static void ResetWaterNightAndWeather(ShaderMaterial material)
    {
        material.SetShaderParameter(ParamMoonIllumination, 0.0f);
        material.SetShaderParameter(ParamMoonGlintGain, 0.0f);
        material.SetShaderParameter(ParamRainDimpleStrength, 0.0f);
        material.SetShaderParameter(ParamStormDarkening, 0.0f);
        material.SetShaderParameter(ParamLightningWaterFlash, 0.0f);
        material.SetShaderParameter(ParamRainRippleTime, 0.0f);
    }

    private void ApplyWaterMask(ShaderMaterial material)
    {
        if (_inlandMask is { } inland)
        {
            Vector4 rect = inland.Rect;
            rect.X -= (float)(_renderOrigin?.East ?? 0);
            rect.Y += (float)(_renderOrigin?.North ?? 0);
            material.SetShaderParameter("inland_tex", inland.Texture);
            material.SetShaderParameter("inland_rect", rect);
            material.SetShaderParameter("inland_enabled", true);
        }

        if (_waterMask is null || _waterMaskTexture is null)
        {
            material.SetShaderParameter("mask_enabled", 0.0f);
            return;
        }

        material.SetShaderParameter("mask_tex", _waterMaskTexture);
        material.SetShaderParameter("mask_rect", WaterMaskLoader.Rect(_waterMask, _renderOrigin));
        material.SetShaderParameter("mask_enabled", 1.0f);
    }

    /// <summary>
    /// Shifts every world-space rect the terrain shader uses into render space. The
    /// mesh vertices stay in absolute ENU; the single world-root parent carries the
    /// floating-origin translation, so a rebase only updates these uniforms.
    /// </summary>
    public void SetRenderOrigin(RenderOrigin origin)
    {
        _renderOrigin = origin;
        _farWater?.SetRenderOrigin(origin);
        if (_material is null)
        {
            return;
        }

        SetTerrainParameter("map_rect", MapRect());
        ApplyRockOriginWrap(_material);
        ApplyGroundDetailOriginWrap(_material);
        ApplyGroundDetailOriginWrap(_lowlandMaterial);
        ApplyTerrainFocus();
        if (_hasCloudShadowInput && !_cloudShadowsWereInactive)
            ApplyCloudShadows(force: true);
        ApplyCanopyEastRect(_material);
        ApplyCanopyEastRect(_lowlandMaterial);
        SetTerrainParameter("forest_page_origin",
            new Vector2((float)origin.East, (float)-origin.North));
        ApplyWaterMask(_material);
        ApplyWaterMask(_lowlandMaterial);
        if (_seaNode?.MaterialOverride is ShaderMaterial seaMaterial)
            ApplyWaterMask(seaMaterial);
        if (_seaMaterial is not null)
            ApplyWaterOrtho(_seaMaterial);
        if (_riverMaterial is not null)
        {
            ApplyWaterOrtho(_riverMaterial);
            ApplyRiverOrigin(_riverMaterial);
        }
        // Force the inset pass to re-apply its rects instead of early-returning on
        // the unchanged inset key.
        _insetKey = "";
        UpdateInsets();
        ApplyDetailOrtho();
    }

    private Vector4 MapRect()
    {
        float half = (float)(GeographicTerrain is null ? _mapHalfMeters : _map.Meta.HalfExtentMeters);
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        return new Vector4(-half - ox, -half + oz, 2.0f * half, 2.0f * half);
    }

    private void ApplyCanopyEastRect(ShaderMaterial material)
    {
        if (_canopyEastRect is not { } eastRect)
        {
            return;
        }

        (float x, float y, float z, float w) = eastRect.ToShaderRect(
            _renderOrigin?.East ?? 0.0, _renderOrigin?.North ?? 0.0);
        material.SetShaderParameter("canopy_east_rect", new Vector4(x, y, z, w));
    }

    private void ConfigureInsets()
    {
        _insetCache.Clear();
        _insets.Clear();
        SyncInsets();
    }

    /// <summary>
    /// Loads textures for newly resident layers and drops textures for unloaded ones,
    /// reusing already decoded textures. Called at build and when patches change.
    /// </summary>
    private void SyncInsets()
    {
        if (_material is null)
        {
            return;
        }

        var wanted = new HashSet<string>();
        foreach (TerrainLayer layer in _map.Layers)
        {
            if (layer.Map.SourceDirectory == _textureDirectory)
            {
                continue;
            }

            string id = layer.Map.Meta.Id;
            wanted.Add(id);
            if (_insetCache.TryGetValue(id, out Inset? cached))
            {
                cached.Layer = layer;
                continue;
            }

            string path = $"{layer.Map.SourceDirectory}/{layer.Map.Meta.OrthoFile}";
            if (!FileAccess.FileExists(path))
            {
                continue;
            }

            if (_ready)
            {
                if (!_pendingInsets.ContainsKey(id))
                {
                    string asyncPath = path;
                    _pendingInsets[id] = (layer, Task.Run(() => DecodeImage(asyncPath)));
                }
                continue;
            }

            Texture2D? texture = LoadTexture(path);
            if (texture is null)
            {
                continue;
            }

            _insetCache[id] = new Inset { Layer = layer, Texture = texture };
        }

        var stale = new List<string>();
        foreach (string id in _insetCache.Keys)
        {
            if (!wanted.Contains(id))
            {
                stale.Add(id);
            }
        }

        foreach (string id in stale)
        {
            _insetCache.Remove(id);
        }

        var stalePending = new List<string>();
        foreach (string id in _pendingInsets.Keys)
        {
            if (!wanted.Contains(id))
            {
                stalePending.Add(id);
            }
        }

        foreach (string id in stalePending)
        {
            _pendingInsets.Remove(id);
        }

        _insets.Clear();
        _insets.AddRange(_insetCache.Values);
        _insetKey = "";
        UpdateInsets();
    }

    private void DrainPendingInsets()
    {
        if (_pendingInsets.Count == 0)
        {
            return;
        }

        string? finishedId = null;
        foreach ((string id, (TerrainLayer _, Task<Image?> task)) in _pendingInsets)
        {
            if (task.IsCompleted)
            {
                finishedId = id;
                break;
            }
        }

        if (finishedId is null)
        {
            return;
        }

        (TerrainLayer layer, Task<Image?> doneTask) = _pendingInsets[finishedId];
        _pendingInsets.Remove(finishedId);
        using Image? image = doneTask.IsCompletedSuccessfully ? doneTask.Result : null;
        if (image is null)
        {
            return;
        }

        _insetCache[finishedId] = new Inset
        {
            Layer = layer,
            Texture = ImageTexture.CreateFromImage(image),
        };
        _insets.Clear();
        _insets.AddRange(_insetCache.Values);
        _insetKey = "";
        UpdateInsets();
    }

    private void UpdateInsets()
    {
        if (_material is null || _insets.Count == 0)
        {
            return;
        }

        double east = _focus.X;
        double north = -_focus.Z;
        Inset? mid = null;
        Inset? local = null;
        foreach (Inset inset in _insets)
        {
            TerrainLayer layer = inset.Layer;
            double half = layer.Map.HalfExtent;
            if (Math.Abs(east - layer.OffsetEast) > half
                || Math.Abs(north - layer.OffsetNorth) > half)
            {
                continue;
            }

            if (half <= 50_000.0)
            {
                if (IsBetterInset(local, inset, east, north))
                {
                    local = inset;
                }
            }
            else if (IsBetterInset(mid, inset, east, north))
            {
                mid = inset;
            }
        }

        string key = $"{mid?.Layer.Map.Meta.Id ?? "-"}|{local?.Layer.Map.Meta.Id ?? "-"}";
        if (key == _insetKey)
        {
            return;
        }

        _insetKey = key;
        ApplyInset("mid", mid);
        ApplyInset("local", local);
    }

    /// <summary>
    /// Prefer the finest layer covering the focus. At equal extent (the 400 km regional
    /// and 400 km mountain layers) prefer the one whose centre is nearest, so a resident
    /// mountain patch wins over the regional background inside its coverage.
    /// </summary>
    private static bool IsBetterInset(
        Inset? current, Inset candidate, double east, double north)
    {
        if (current is null)
        {
            return true;
        }

        double half = candidate.Layer.Map.HalfExtent;
        double currentHalf = current.Layer.Map.HalfExtent;
        if (half < currentHalf)
        {
            return true;
        }

        if (half > currentHalf)
        {
            return false;
        }

        double spacing = candidate.Layer.Map.Spacing;
        double currentSpacing = current.Layer.Map.Spacing;
        if (spacing < currentSpacing)
        {
            return true;
        }

        if (spacing > currentSpacing)
        {
            return false;
        }

        double dx = east - candidate.Layer.OffsetEast;
        double dn = north - candidate.Layer.OffsetNorth;
        double cdx = east - current.Layer.OffsetEast;
        double cdn = north - current.Layer.OffsetNorth;
        return dx * dx + dn * dn < cdx * cdx + cdn * cdn;
    }

    private void ApplyDetailOrtho()
    {
        if (_patchManager is null || _patchManager.DetailOrthoTexture is null)
        {
            SetTerrainParameter("detail_enabled", 0.0f);
            return;
        }

        Vector4 rect = _patchManager.DetailOrthoRect;
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        SetTerrainParameter("detail_tex", _patchManager.DetailOrthoTexture);
        SetTerrainParameter(
            "detail_rect", new Vector4(rect.X - ox, rect.Y + oz, rect.Z, rect.W));
        SetTerrainParameter("ortho_tile_coverage", _patchManager.DetailOrthoCoverage);
        SetTerrainParameter("ortho_coarse_tiles", _patchManager.DetailOrthoCoarseCoverage);
        SetTerrainParameter("detail_enabled", 1.0f);
    }

    private void ApplyInset(string prefix, Inset? inset)
    {
        if (inset is null)
        {
            SetTerrainParameter($"{prefix}_enabled", 0.0f);
            return;
        }

        TerrainLayer layer = inset.Layer;
        float half = (float)layer.Map.HalfExtent;
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        float centerX = (float)layer.OffsetEast - ox;
        float centerZ = (float)(-layer.OffsetNorth) + oz;
        SetTerrainParameter($"{prefix}_tex", inset.Texture);
        SetTerrainParameter(
            $"{prefix}_rect",
            new Vector4(centerX - half, centerZ - half, half * 2.0f, half * 2.0f));
        SetTerrainParameter($"{prefix}_enabled", 1.0f);
    }

    private static Texture2D? LoadTexture(string path)
    {
        using Image? image = DecodeImage(path);
        return image is null ? null : ImageTexture.CreateFromImage(image);
    }

    private static Image? DecodeImage(string path)
    {
        // Plain .bin buffers are used instead of imported images so the source survives
        // export (imported .jpg/.png originals are not shipped in the PCK).
        string global = ProjectSettings.GlobalizePath(path);
        byte[] bytes = !string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && File.Exists(global)
            ? File.ReadAllBytes(global)
            : FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            GD.PushError($"Terrain texture missing or unreadable: {path}");
            return null;
        }

        var image = new Image();
        Error error = path.EndsWith(".jpg.bin")
            ? image.LoadJpgFromBuffer(bytes)
            : image.LoadPngFromBuffer(bytes);
        if (error != Error.Ok)
        {
            GD.PushError($"Terrain texture decode failed ({error}): {path}");
            return null;
        }

        image.GenerateMipmaps();
        return image;
    }

    private void AddWaterPlane()
    {
        var shaderMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/water_plane.gdshader"),
        };
        _seaMaterial = shaderMaterial;
        ApplyWaterNormals(shaderMaterial);
        ApplyWaterMask(shaderMaterial);
        ApplyWaterEnvironment(shaderMaterial);
        ApplySeaVolumetricCloudUniforms(shaderMaterial);
        if (_hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.Enabled)
        {
            _volumetricCloudShadow.ApplyTo(shaderMaterial);
        }
        ApplyWaterOrtho(shaderMaterial);
        UpdateWaterNightAndWeather(force: true);
        if (_hasCloudShadowInput && !_cloudShadowsWereInactive)
            ApplyCloudShadowsToMaterial(
                shaderMaterial,
                in _lastCloudShadowParams,
                new Vector2(_lastCloudShadowParams.OffsetX, _lastCloudShadowParams.OffsetZ));
        // Curvature matches the far terrain in the default mode. The legacy
        // diagnostic keeps the old flat sea so before/after captures differ
        // only by this workstream.
        shaderMaterial.SetShaderParameter("curvature", _legacyFar || Globe is not null ? 0.0f : 1.0f);

        _seaNode = new MeshInstance3D
        {
            Name = "Sea",
            Mesh = Globe is null ? BuildSeaMesh() : null,
            MaterialOverride = shaderMaterial,
            Position = new Vector3(0.0f, 0.3f, 0.0f),
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        AddChild(_seaNode);
    }

    /// <summary>
    /// Camera-following sea plane, sized to the view range plus a margin. 128 × 128
    /// subdivisions give 2–3 km cells, so the curvature displacement is a curve
    /// rather than a linear interpolation over 100 km continental cells.
    /// </summary>
    private PlaneMesh BuildSeaMesh()
    {
        // Always extend past the curved-Earth tangent horizon (107 km at 900 m, 195 km at 3 km)
        // even when reduced visibility shrinks _outerViewMeters to 30 km.
        double radius = Math.Max(_outerViewMeters + 30_000.0, 220_000.0);
        float size = (float)(2.0 * radius);
        return new PlaneMesh
        {
            Size = new Vector2(size, size),
            SubdivideWidth = 128,
            SubdivideDepth = 128,
        };
    }
}
