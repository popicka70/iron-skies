using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Atmosphere;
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
    private const float ChunkLiftMeters = (float)IronSkies.FlightModel.World.DrawnTerrain.MeshLiftM;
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
    private Texture2D? _seaMaskTexture;
    private CoastalCliffCatalog? _coastalCliffs;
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
    private static readonly StringName ParamAirfieldOrthoTex = new("airfield_ortho_tex");
    private static readonly StringName ParamAirfieldOrthoRect = new("airfield_ortho_rect");
    private static readonly StringName ParamAirfieldOrthoEnabled = new("airfield_ortho_enabled");
    private AirfieldOrthoPack? _airfieldOrthoPack;
    private string? _appliedAirfieldOrthoId;
    private double _appliedAirfieldOriginEast = double.NaN;
    private double _appliedAirfieldOriginNorth = double.NaN;
    private bool _airfieldOrthoAppliedValid;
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
    private float _fogSkyAffect = (float)AtmosphericFogModel.ClearSkyAffect;
    private float _fogAerialPerspective = (float)AtmosphericFogModel.ClearAerialPerspective;
    private float _fogBegin = (float)AtmosphericFogModel.ClearBeginMaxMeters;
    private float _fogEnd = (float)DefaultViewRangeMeters;
    private float _fogCurve = (float)AtmosphericFogModel.ClearCurve;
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
    private bool _insetAppliedValid;
    private Inset? _appliedMidInset;
    private Inset? _appliedLocalInset;
    private long _startedTimestamp;
    private int _hitchCount;
    private double _worstFrameMs;
    private double _worstFocusUpdateMs;

    /// <summary>False when <c>--no-forests</c> asks for the pre-spec-0017 view.</summary>
    public bool EnableForestCanopy { get; set; } = true;

    /// <summary>False when <c>--no-ground-detail</c> asks for the legacy value-noise ground detail.</summary>
    public bool EnableGroundDetail { get; set; } = true;

    /// <summary>False when <c>--no-ground-mask</c> disables OSM structure/road terrain splatting.</summary>
    public bool EnableGroundMask { get; set; } = true;

    internal TerrainGroundMaskCache GroundMaskCache { get; } = new();
    internal BakedUrbanLodCache BakedLodCache { get; } = new();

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
        "8_urban_residential",
        "9_urban_industrial",
    ];
    private static Texture2DArray? _cachedGroundDetailAlbedo;
    private static Texture2DArray? _cachedGroundDetailNormal;
    private static bool _groundDetailLoadAttempted;

    private static readonly bool IsHeadlessDisplay =
        DisplayServer.GetName().Equals("headless", StringComparison.OrdinalIgnoreCase);

    internal ShaderMaterial? ForestCanopyMaterial =>
        EnableForestCanopy && !IsHeadlessDisplay ? _material : null;

    internal ShaderMaterial? ForestCanopyLowlandMaterial =>
        EnableForestCanopy && !IsHeadlessDisplay ? _lowlandMaterial : null;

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
        _seaMaskTexture = waterMask is null || DisplayServer.GetName() == "headless"
            ? null : WaterMaskLoader.CreateSeaDiscardTexture(waterMask, map);
        _coastalCliffs = LoadCoastalCliffCatalog();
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
        ApplyCoastalCliffUniforms(force: true);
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
                CoastalCliffs = _coastalCliffs,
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
        BakedLodCache.Dispose();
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
        GroundMaskCache.Prewarm();
        BakedLodCache.Prewarm();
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

}
