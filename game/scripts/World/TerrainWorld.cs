using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.World;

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
    private readonly List<Vector2I> _removals = new(64);
    private readonly List<Inset> _insets = new();
    private readonly Dictionary<string, Inset> _insetCache = new();

    private ITerrainSource _map = null!;
    private ShaderMaterial _material = null!;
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
    private MeshInstance3D? _seaNode;
    private ShaderMaterial? _seaMaterial;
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
    private float _lowSunWeight;
    private double _windSpeedMs = 2.5;
    private double _windFromDegrees = 225.0;
    private (ImageTexture Texture, Vector4 Rect)? _inlandMask;
    private ForestCanopyRect? _canopyEastRect;
    private string _textureDirectory = "";
    private Vector3 _focus;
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

    internal ShaderMaterial? ForestCanopyMaterial =>
        EnableForestCanopy && DisplayServer.GetName() != "headless" ? _material : null;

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
        _lodDebug = Array.IndexOf(args, "--lod-debug-ortho") >= 0 ? 2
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
        _material = CreateMaterial(map, _textureDirectory);
        if (GeographicTerrain is { } geographic && DisplayServer.GetName() != "headless")
            _geodeticImagery = new GeodeticImagery(geographic, _material);
        if (_waterways is not null && _waterwayData is not null)
        {
            _riverMaterial = CreateWaterMaterial();
            bool useMask = Globe is null && !_legacyFar && DisplayServer.GetName() != "headless";
            if (useMask)
            {
                _farWater = new FarWaterMask { Name = "FarWaterMask" };
                AddChild(_farWater);
                _farWater.Build(_waterwayData, _material);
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
                GeographicHeight = GeographicTerrain is null ? null : GeographicFarHeightAt,
            };
            AddChild(_farTerrain);
            _farTerrain.Build(_material, _mapHalfMeters, FarMeshHeightAt);
            if (_lodDebug == 1)
                _farTerrain.SetLodTint();
            _farTerrain.SetOuterRadius(_outerViewMeters);
        }

        AddWaterPlane();
        if (Globe is not null && _farTerrain is not null)
            _farTerrain.GlobeSea = _seaNode;
        _startedTimestamp = Stopwatch.GetTimestamp();
        _ready = true;
    }

    /// <summary>Measured main-thread frame stalls (&gt; 50 ms) since the last reset.</summary>
    public int HitchCount => _hitchCount;
    public double WorstFrameMilliseconds => _worstFrameMs;
    public double WorstFocusUpdateMilliseconds => _worstFocusUpdateMs;

    public override void _ExitTree()
    {
        _farTerrain?.Shutdown();
        _farTerrain = null;
        if (GeographicTerrain is { } geographic)
            GD.Print($"[geodetic] final: {geographic.Residency}; {_geodeticImagery?.Residency}");
        if (GeographicCollision is { } collision)
            GD.Print($"[geodetic] collision: {collision.Residency}");
        _geodeticImagery?.Dispose();
        _patchManager?.Detail?.Dispose();
        _patchManager = null;
    }

    /// <summary>Builds every chunk around a position immediately (used at spawn).</summary>
    public void Prewarm(Vector3 focus)
    {
        if (!_ready)
        {
            return;
        }

        SetFocus(focus, immediatePatches: true);
        _pendingChunks.Clear();
        _nextPendingChunk = 0;
        ComputeDesired();
        foreach ((Vector2I key, int lod) in _desired)
        {
            if (_chunks.TryGetValue(key, out Chunk? existing) && existing.Lod == lod)
            {
                continue;
            }

            ApplyChunk(key, lod);
        }

        _farTerrain?.Prewarm(focus.X, -focus.Z, _outerViewMeters);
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
        _material?.SetShaderParameter("lod_debug", mode);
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

        if (_farTerrain is not null && _farTerrain.SampleRenderedSurface(east, north, out height, out normal))
        {
            sourceLabel = "far_polar";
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
        if (Globe is { } globe)
        {
            var uvs = arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            double half = ChunkSizeMeters / 2.0;
            double cEast = -_mapHalfMeters + key.X * ChunkSizeMeters + half;
            double cNorth = -_mapHalfMeters + key.Y * ChunkSizeMeters + half;
            var p = new Vector2((float)(east - cEast), (float)(cNorth - north));
            for (int i = 0; i < indices.Length; i += 3)
            {
                int a = indices[i], b = indices[i + 1], c = indices[i + 2];
                Vector2 ab = uvs[b] - uvs[a], ac = uvs[c] - uvs[a], ap = p - uvs[a];
                float denom = ab.Cross(ac);
                if (Math.Abs(denom) < 1e-8f) continue;
                float wB = ap.Cross(ac) / denom, wC = ab.Cross(ap) / denom, wA = 1.0f - wB - wC;
                if (wA >= -1e-3f && wB >= -1e-3f && wC >= -1e-3f)
                {
                    Vector3 v = vertices[a] * wA + vertices[b] * wB + vertices[c] * wC;
                    Vector3 n = (normals[a] * wA + normals[b] * wB + normals[c] * wC).Normalized();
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
                height = (vertices[a] * wA + vertices[b] * wB + vertices[c] * wC).Y;
                normal = (normals[a] * wA + normals[b] * wB + normals[c] * wC).Normalized();
                return true;
            }
        }
        return false;
    }

    public int ResidentChunks => _chunks.Count;

    public void SetFocus(Vector3 focus, bool immediatePatches = false)
    {
        _focus = focus;
        _geodeticImagery?.SetFocus(focus.X, -focus.Z, immediatePatches);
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

    private double GeographicFarHeightAt(double east, double north, double radius)
    {
        if (radius <= 16_000)
            return FarMeshHeightAt(east, north);
        if (radius < 40_000)
            return Blend(FarMeshHeightAt(east, north), At(GeodeticTerrain.Mid),
                (radius - 16_000) / 24_000);
        if (radius <= 80_000)
            return At(GeodeticTerrain.Mid);
        if (radius < 130_000)
            return Blend(At(GeodeticTerrain.Mid), At(GeodeticTerrain.Coarse),
                (radius - 80_000) / 50_000);
        return At(GeodeticTerrain.Coarse);

        double At(int level)
        {
            double h = GeographicTerrain!.HeightAt(east, north, level);
            return MeshWaterHeight(east, north, h, h);
        }

        static double Blend(double a, double b, double t) => a + (b - a) * (t * t * (3 - 2 * t));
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

        // Drop chunks that are out of range.
        _removals.Clear();
        foreach (Vector2I key in _chunks.Keys)
        {
            if (!_desired.ContainsKey(key))
            {
                _removals.Add(key);
            }
        }

        foreach (Vector2I key in _removals)
        {
            Chunk chunk = _chunks[key];
            RemoveChild(chunk.Node);
            chunk.Node.QueueFree();
            _chunks.Remove(key);
        }

        _pendingChunks.Clear();
        _nextPendingChunk = 0;
        foreach ((Vector2I key, int lod) in _desired)
        {
            if (!_chunks.TryGetValue(key, out Chunk? existing) || existing.Lod != lod)
                _pendingChunks.Add(key);
        }
        // A stale mesh still covers the ground. Rebuilding it ahead of a missing
        // chunk can starve the moving edge of the near field after a ring change.
        _pendingChunks.Sort(ComparePendingChunks);
    }

    private void UpdateChunks()
    {
        // Refresh the desired ring on the slower timer, but spend the shared
        // budget each frame so a full ring invalidation can drain during flight.
        for (int built = 0;
            built < BuildsPerUpdate && _nextPendingChunk < _pendingChunks.Count;
            built++)
        {
            if (StreamBudget.RemainingMilliseconds < 0.5)
            {
                break;
            }

            Vector2I key = _pendingChunks[_nextPendingChunk++];
            long buildStart = Stopwatch.GetTimestamp();
            ApplyChunk(key, _desired[key]);
            double buildMs = ElapsedMilliseconds(buildStart);
            StreamBudget.Consume(buildMs);
            PerfTrace.AddTerrain(buildMs);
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
        ArrayMesh mesh = BuildGridMesh(
            east, north,
            ChunkSizeMeters,
            25 << lod);

        if (_chunks.TryGetValue(key, out Chunk? chunk))
        {
            chunk.Node.Mesh = mesh;
            chunk.Lod = lod;
            if (_lodDebug == 1)
                SetChunkLodTint(chunk.Node, lod);
            chunk.Node.CastShadow = lod <= 1
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off;
            return;
        }

        var node = new MeshInstance3D
        {
            Name = $"Chunk_{key.X}_{key.Y}",
            Mesh = mesh,
            MaterialOverride = _material,
            Layers = 1u | TerrainDecalLayer,
            CastShadow = lod <= 1
                ? GeometryInstance3D.ShadowCastingSetting.On
                : GeometryInstance3D.ShadowCastingSetting.Off,
            Position = new Vector3(0.0f, ChunkLiftMeters, 0.0f),
        };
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
        Vector2I center = ChunkCenter(_focus);
        const int radiusChunks = (NearRadiusMeters / ChunkSizeMeters) + 1;

        for (int cy = center.Y - radiusChunks; cy <= center.Y + radiusChunks; cy++)
        {
            if (cy < 0 || cy >= _chunksPerAxis)
            {
                continue;
            }

            for (int cx = center.X - radiusChunks; cx <= center.X + radiusChunks; cx++)
            {
                if (cx < 0 || cx >= _chunksPerAxis)
                {
                    continue;
                }

                var key = new Vector2I(cx, cy);
                double distanceSquared = ChunkDistanceSquared(key);
                if (distanceSquared > (double)NearRadiusMeters * NearRadiusMeters)
                {
                    continue;
                }

                int lod = distanceSquared <= 2_500.0 * 2_500.0 ? 0
                    : distanceSquared <= 5_000.0 * 5_000.0 ? 1
                    : distanceSquared <= 8_000.0 * 8_000.0 ? 2
                    : 3;
                _desired[key] = lod;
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

    private ArrayMesh BuildGridMesh(
        double originEast, double originNorth, int sizeMeters, int stepMeters)
    {
        if (Globe is { } globe)
            return BuildGlobeGrid(globe, originEast, originNorth, sizeMeters, stepMeters);

        int quads = sizeMeters / stepMeters;
        int side = quads + 1;
        int vertexCount = side * side;
        var vertices = new Vector3[vertexCount];
        var normals = new Vector3[vertexCount];
        var indices = new int[quads * quads * 6];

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

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = vertices;
        arrays[(int)Mesh.ArrayType.Normal] = normals;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
    }

    private const int GlobeEdgeStep = 25;
    private const int GlobeSampleSide = ChunkSizeMeters / GlobeEdgeStep + 3;
    private (double Height, double Raw, bool Valid)[]? _globeHeightSamples;

    private ArrayMesh BuildGlobeGrid(GlobeRender globe, double east, double north, int size, int step)
    {
        int quads = size / step, side = quads + 1;
        double half = size / 2.0;
        var anchor = globe.UnitAt(east + half, north + half).Basis;
        var vertices = new List<Vector3>(side * side + 4 * size / GlobeEdgeStep);
        var normals = new List<Vector3>(vertices.Capacity);
        var uv = new List<Vector2>(vertices.Capacity);
        var geographicUv = GeographicTerrain is null ? null : new List<Vector2>(vertices.Capacity);
        var indices = new List<int>(quads * quads * 6);

        // The centre and the four normal probes reuse the padded regular lattice.
        // Mixed-LOD edge/fan samples keep their own coordinates and shoulder mode.
        int sampleSide = side + 2;
        var samples = size == ChunkSizeMeters
            ? _globeHeightSamples ??= new (double, double, bool)[GlobeSampleSide * GlobeSampleSide]
            : null;
        if (samples is not null)
            Array.Clear(samples, 0, sampleSide * sampleSide);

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

        int Add(int x, int z, int sampleStep)
        {
            double e = east + x, n = north + z;
            Vector2 lonLat = default;
            var surface = geographicUv is null ? globe.SurfaceAt(e, n) : globe.SurfaceAt(e, n, out lonLat);
            double profiled = Sample(x, z, sampleStep, out double raw);
            double height = MeshWaterHeight(e, n, profiled, raw) + ChunkLiftMeters;
            double dx = Sample(x - sampleStep, z, sampleStep, out _) -
                Sample(x + sampleStep, z, sampleStep, out _);
            double dz = Sample(x, z + sampleStep, sampleStep, out _) -
                Sample(x, z - sampleStep, sampleStep, out _);
            var normal = new Vector3((float)dx, 2 * sampleStep, (float)dz).Normalized();
            int index = vertices.Count;
            vertices.Add(GlobeRender.MeshPosition(anchor, surface, height));
            normals.Add(GlobeRender.MeshNormal(anchor, surface, normal));
            uv.Add(new Vector2((float)(x - half), (float)(half - z)));
            geographicUv?.Add(lonLat);
            return index;
        }

        for (int z = 0; z <= quads; z++)
        for (int x = 0; x <= quads; x++)
            Add(x * step, z * step, x == 0 || z == 0 || x == quads || z == quads ? GlobeEdgeStep : step);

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
                    int extra = Add(x + t * dx, z + t * dz, GlobeEdgeStep);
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
            int centre = Add(e + step / 2, n + step / 2, step);
            Edge(centre, a, c, e, n, 0, 1, x == 0);
            Edge(centre, c, d, e, n + step, 1, 0, z == quads - 1);
            Edge(centre, d, b, e + step, n + step, 0, -1, x == quads - 1);
            Edge(centre, b, a, e + step, n, -1, 0, z == 0);
        }

        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = vertices.ToArray();
        arrays[(int)Mesh.ArrayType.Normal] = normals.ToArray();
        arrays[(int)Mesh.ArrayType.TexUV] = uv.ToArray();
        if (geographicUv is not null)
            arrays[(int)Mesh.ArrayType.TexUV2] = geographicUv.ToArray();
        arrays[(int)Mesh.ArrayType.Index] = indices.ToArray();
        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        return mesh;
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
            for (int i = 0; i < indices.Length; i += 3)
            {
                int a = indices[i], b = indices[i + 1], c = indices[i + 2];
                Vector2 ab = uv[b] - uv[a], ac = uv[c] - uv[a], ap = p - uv[a];
                float wB = ap.Cross(ac) / ab.Cross(ac), wC = ab.Cross(ap) / ab.Cross(ac);
                if (wB >= -1e-5f && wC >= -1e-5f && wB + wC <= 1.00001f)
                    return (chunk.Node.GlobalTransform * (vertices[a] +
                        (vertices[b] - vertices[a]) * wB + (vertices[c] - vertices[a]) * wC)).Y;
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

    private ShaderMaterial CreateMaterial(ITerrainSource map, string directory)
    {
        var shader = GD.Load<Shader>("res://assets/shaders/terrain.gdshader");
        var material = new ShaderMaterial { Shader = shader };
        material.SetShaderParameter("lod_debug", _lodDebug);

        Texture2D? ortho = GeographicTerrain is null ? LoadTexture($"{directory}/{map.Meta.OrthoFile}") : null;
        Texture2D? landcover = GeographicTerrain is null ? LoadTexture($"{directory}/{map.Meta.LandcoverFile}") : null;
        material.SetShaderParameter("geo_photo", GeographicTerrain is not null);
        _orthoTexture = ortho;
        if (ortho is not null)
        {
            material.SetShaderParameter("ortho_tex", ortho);
        }

        if (landcover is not null)
        {
            material.SetShaderParameter("landcover_tex", landcover);
        }

        // Far forest canopy (spec 0017): the forest bundle writes a mask over the
        // same map rect as the landcover. Absent bundle = canopy stays disabled.
        // Under --globe, an optional east canopy page extends coverage beyond +2,000 km
        // without changing the flat bundle or flat VRAM budget (absent = off).
        Texture2D? canopy = EnableForestCanopy
            ? LoadTexture($"{directory}/forests/canopy.png.bin") : null;
        if (canopy is not null)
        {
            material.SetShaderParameter("canopy_tex", canopy);
            material.SetShaderParameter("canopy_enabled", 1.0f);
            material.SetShaderParameter("canopy_height_m", 22.0f);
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
                        material.SetShaderParameter("canopy_east_tex", canopyEast);
                        material.SetShaderParameter("canopy_east_enabled", 1.0f);
                        ApplyCanopyEastRect(material);
                        GD.Print($"Terrain: east forest canopy loaded from {directory}/forests/{canopyManifest.CanopyEastFile}");
                    }
                }
            }
        }

        material.SetShaderParameter("map_rect", MapRect());
        ApplyWaterMask(material);
        return material;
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
        material.SetShaderParameter("lod_debug", _lodDebug == 1);
        ApplyWaterLighting(material);
        double rad = _windFromDegrees * Math.PI / 180.0;
        // Meteorological "from" direction -> world XZ direction the air moves to.
        material.SetShaderParameter("wind_dir", new Vector2(
            (float)-Math.Sin(rad), (float)Math.Cos(rad)));
        material.SetShaderParameter("wind_speed", (float)_windSpeedMs);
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
        material.SetShaderParameter("river_render_origin", new Vector2(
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
        Color? fogLightColor = null, float lowSunWeight = 0.0f, float fogSkyAffect = 0.30f)
    {
        _sunDirection = sunDirection.Normalized();
        _sunColour = sunColour;
        _sunEnergy = sunEnergy;
        _skyTop = skyTop;
        _skyHorizon = skyHorizon;
        _skySolarHorizon = skySolarHorizon ?? skyHorizon;
        _skyAntiSolarHorizon = skyAntiSolarHorizon ?? skyHorizon;
        _fogLightColor = fogLightColor ?? skyHorizon;
        _lowSunWeight = lowSunWeight;
        _fogSkyAffect = Globe?.ShowHorizon == true ? 0.0f : fogSkyAffect;
        if (_riverMaterial is not null)
            ApplyWaterEnvironment(_riverMaterial);
        if (_farWater is not null)
            ApplyWaterLighting(_material);
        if (_seaMaterial is not null)
            ApplyWaterEnvironment(_seaMaterial);
    }

    private void ApplyWaterLighting(ShaderMaterial material)
    {
        material.SetShaderParameter("sun_direction", _sunDirection);
        material.SetShaderParameter("sun_color", _sunColour);
        material.SetShaderParameter("sun_energy", _sunEnergy);
        material.SetShaderParameter("sky_top", _skyTop);
        material.SetShaderParameter("sky_horizon", _skyHorizon);
        if (material == _seaMaterial)
        {
            material.SetShaderParameter("sky_solar_horizon", _skySolarHorizon);
            material.SetShaderParameter("sky_antisolar_horizon", _skyAntiSolarHorizon);
            material.SetShaderParameter("fog_light_color", _fogLightColor);
            material.SetShaderParameter("fog_sky_affect", _fogSkyAffect);
            material.SetShaderParameter("low_sun_weight", _lowSunWeight);
            material.SetShaderParameter("globe_outer_m", (float)_outerViewMeters);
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

        _material.SetShaderParameter("map_rect", MapRect());
        ApplyCanopyEastRect(_material);
        _material.SetShaderParameter("forest_page_origin",
            new Vector2((float)origin.East, (float)-origin.North));
        ApplyWaterMask(_material);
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
            _material.SetShaderParameter("detail_enabled", 0.0f);
            return;
        }

        Vector4 rect = _patchManager.DetailOrthoRect;
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        _material.SetShaderParameter("detail_tex", _patchManager.DetailOrthoTexture);
        _material.SetShaderParameter(
            "detail_rect", new Vector4(rect.X - ox, rect.Y + oz, rect.Z, rect.W));
        _material.SetShaderParameter("ortho_tile_coverage", _patchManager.DetailOrthoCoverage);
        _material.SetShaderParameter("ortho_coarse_tiles", _patchManager.DetailOrthoCoarseCoverage);
        _material.SetShaderParameter("detail_enabled", 1.0f);
    }

    private void ApplyInset(string prefix, Inset? inset)
    {
        if (inset is null)
        {
            _material.SetShaderParameter($"{prefix}_enabled", 0.0f);
            return;
        }

        TerrainLayer layer = inset.Layer;
        float half = (float)layer.Map.HalfExtent;
        float ox = (float)(_renderOrigin?.East ?? 0.0);
        float oz = (float)(_renderOrigin?.North ?? 0.0);
        float centerX = (float)layer.OffsetEast - ox;
        float centerZ = (float)(-layer.OffsetNorth) + oz;
        _material.SetShaderParameter($"{prefix}_tex", inset.Texture);
        _material.SetShaderParameter(
            $"{prefix}_rect",
            new Vector4(centerX - half, centerZ - half, half * 2.0f, half * 2.0f));
        _material.SetShaderParameter($"{prefix}_enabled", 1.0f);
    }

    private static Texture2D? LoadTexture(string path)
    {
        // Plain .bin buffers are used instead of imported images so the source survives
        // export (imported .jpg/.png originals are not shipped in the PCK).
        byte[] bytes = FileAccess.GetFileAsBytes(path);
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
        return ImageTexture.CreateFromImage(image);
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
        ApplyWaterOrtho(shaderMaterial);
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
        float size = (float)(2.0 * (_outerViewMeters + 30_000.0));
        return new PlaneMesh
        {
            Size = new Vector2(size, size),
            SubdivideWidth = 128,
            SubdivideDepth = 128,
        };
    }
}
