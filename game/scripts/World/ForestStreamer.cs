using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Text.Json;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Streams and renders forests (spec 0017) in three tiers: near MultiMesh trees
/// (≤2 km, six species, two mesh LODs), mid crossed billboards (2–8 km) and the
/// far canopy layer in <c>terrain.gdshader</c>. A 16 km forest tile carries wood
/// polygons plus 16 m coverage/leaf grids; placement is seeded from the tile
/// coordinates, so every client builds the same forest. Work is chunked across
/// frames with a fixed budget; the steady state allocates nothing.
/// </summary>
public sealed partial class ForestStreamer : Node3D, IForestCanopyQuery
{
    private const int TileMeters = 16000;
    private const double NearRadius = ForestLodModel.DefaultMidHandoverEnd + ForestLodModel.BaseNearRefocusMeters + 50.0;
    private const double MidRadius = ForestLodModel.BaseMidRadiusMeters;
    private const double NearRefocus = ForestLodModel.BaseNearRefocusMeters;
    private const double MidRefocus = ForestLodModel.BaseMidRefocusMeters;
    private const double NearSpacing = ForestNearThinning.SpacingMeters;
    private const double MidCell = 16.0;
    private const int MaxNearPerTile = 40000;
    private const int MaxNearTotal = 50000;
    private const int MaxMidTotal = 420000;
    private const int MaxPoplarNear0 = 4096;
    private const int MaxPoplarNear1 = 8192;
    private const int MaxPoplarMid = 24576;
    private const double NearLod0Radius = ForestLodModel.DefaultNearFadeEnd + ForestLodModel.BaseNearRefocusMeters + 40.0;
    private const double NearImpostorMinRadius = 0.0;
    private const int NearCellGridSide = 320;
    private const double WorkBudgetMs = 2.0;
    // Stream-stall: the per-frame budget actually used, clamped to the shared
    // StreamBudget at the start of each _Process (was the fixed WorkBudgetMs, which
    // summed with the other streamers' budgets past 16.7 ms after a spawn).
    private static double _frameBudgetMs = WorkBudgetMs;
    private const int SpeciesCount = ForestAssets.SpeciesCount;
    private const int CanopySide = 3;
    private const int CanopyPixels = ForestTile.CanopyPixels;

    private sealed class ForestTileEntry
    {
        public int X { get; set; }
        public int Y { get; set; }
        public string File { get; set; } = "";
        public long Bytes { get; set; }
    }

    private sealed class ForestManifest
    {
        public int TileSizeMeters { get; set; }
        public ForestTileEntry[] Tiles { get; set; } = Array.Empty<ForestTileEntry>();
    }

    private struct Instance
    {
        public Transform3D Transform;
        public Color Custom;
    }

    private sealed class ForestLayer
    {
        public readonly MultiMesh[] Buffers = new MultiMesh[2];
        public readonly MultiMeshInstance3D[] Nodes = new MultiMeshInstance3D[2];
        public readonly int Capacity;
        private readonly float _aabbHalfExtent;
        private readonly bool _useCustomData;
        private readonly float[] _sharedBuffer;
        private GeometryInstance3D.ShadowCastingSetting _shadowSetting = GeometryInstance3D.ShadowCastingSetting.Off;
        public int Active = -1;

        public ForestLayer(
            Node3D parent,
            string name,
            Mesh mesh,
            int capacity,
            Dictionary<(int Capacity, bool UseCustomData), float[]> bufferPool,
            float aabbHalfExtent = 9500.0f,
            bool useCustomData = true)
        {
            Capacity = capacity;
            _aabbHalfExtent = aabbHalfExtent;
            _useCustomData = useCustomData;
            int stride = useCustomData ? 16 : 12;
            var key = (capacity, useCustomData);
            if (!bufferPool.TryGetValue(key, out float[]? shared))
            {
                shared = new float[capacity * stride];
                bufferPool[key] = shared;
            }
            _sharedBuffer = shared;

            for (int buffer = 0; buffer < 2; buffer++)
            {
                var multiMesh = new MultiMesh
                {
                    TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                    UseCustomData = useCustomData,
                    Mesh = mesh,
                    InstanceCount = capacity,
                    VisibleInstanceCount = 0,
                };
                Buffers[buffer] = multiMesh;
                var node = new MultiMeshInstance3D
                {
                    Name = $"{name}_{buffer}",
                    Multimesh = multiMesh,
                    CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    Visible = false,
                    GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                };
                Nodes[buffer] = node;
                parent.AddChild(node);
            }
        }

        public int Inactive => Active == 0 ? 1 : 0;

        public void SetShadowCasting(GeometryInstance3D.ShadowCastingSetting setting)
        {
            if (_shadowSetting == setting)
            {
                return;
            }

            _shadowSetting = setting;
            Nodes[0].CastShadow = setting;
            Nodes[1].CastShadow = setting;
        }

        public void Begin(int buffer, Vector3 focus)
        {
            Buffers[buffer].VisibleInstanceCount = 0;
            float h = _aabbHalfExtent;
            Buffers[buffer].CustomAabb = new Aabb(
                new Vector3(focus.X - h, -600.0f, focus.Z - h),
                new Vector3(h * 2.0f, 7000.0f, h * 2.0f));
        }

        public void WriteBulk(int buffer, List<Instance> list)
        {
            int count = Math.Min(list.Count, Capacity);
            if (count > 0)
            {
                // Always upload via MultiMesh.Buffer instead of SetInstanceTransform: the first
                // SetInstanceTransform on an uncached MultiMesh triggers _multimesh_make_local ->
                // RD::buffer_get_data and stalls the main thread for a full GPU frame (~12-15 ms on Ultra).
                float[] buf = _sharedBuffer;
                if (_useCustomData)
                {
                    for (int i = 0; i < count; i++)
                    {
                        Instance inst = list[i];
                        Basis b = inst.Transform.Basis;
                        Vector3 o = inst.Transform.Origin;
                        Color c = inst.Custom;
                        int idx = i * 16;
                        buf[idx + 0] = b.Row0.X;
                        buf[idx + 1] = b.Row0.Y;
                        buf[idx + 2] = b.Row0.Z;
                        buf[idx + 3] = o.X;
                        buf[idx + 4] = b.Row1.X;
                        buf[idx + 5] = b.Row1.Y;
                        buf[idx + 6] = b.Row1.Z;
                        buf[idx + 7] = o.Y;
                        buf[idx + 8] = b.Row2.X;
                        buf[idx + 9] = b.Row2.Y;
                        buf[idx + 10] = b.Row2.Z;
                        buf[idx + 11] = o.Z;
                        buf[idx + 12] = c.R;
                        buf[idx + 13] = c.G;
                        buf[idx + 14] = c.B;
                        buf[idx + 15] = c.A;
                    }
                }
                else
                {
                    for (int i = 0; i < count; i++)
                    {
                        Transform3D t = list[i].Transform;
                        Basis b = t.Basis;
                        Vector3 o = t.Origin;
                        int idx = i * 12;
                        buf[idx + 0] = b.Row0.X;
                        buf[idx + 1] = b.Row0.Y;
                        buf[idx + 2] = b.Row0.Z;
                        buf[idx + 3] = o.X;
                        buf[idx + 4] = b.Row1.X;
                        buf[idx + 5] = b.Row1.Y;
                        buf[idx + 6] = b.Row1.Z;
                        buf[idx + 7] = o.Y;
                        buf[idx + 8] = b.Row2.X;
                        buf[idx + 9] = b.Row2.Y;
                        buf[idx + 10] = b.Row2.Z;
                        buf[idx + 11] = o.Z;
                    }
                }

                Buffers[buffer].Buffer = buf;
            }

            Commit(buffer, count);
        }

        public void Commit(int buffer, int count)
        {
            Buffers[buffer].VisibleInstanceCount = count;
            Nodes[buffer].Visible = count > 0;
            if (Active >= 0 && Active != buffer)
            {
                Nodes[Active].Visible = false;
            }

            Active = buffer;
        }
    }

    private sealed class NearJob
    {
        public GlobeGeodesy.Frame? Anchor;
        public GlobeRender? Globe;
        public double East, North, Agl;
        public double NearRadius, NearLod0Radius;
        public bool ShadowsEnabled;
        public readonly List<int> TileKeys = new(9);
        public readonly List<ForestTile> Tiles = new(9);
        public readonly ulong[] CellClaimed = new ulong[(NearCellGridSide * NearCellGridSide + 63) / 64];
        public List<Instance>[] Lists = null!;
        public int Placed;
        public Task? Worker;
        public bool Uploading;
        public int UploadLayer;
    }

    private sealed class MidJob
    {
        public GlobeGeodesy.Frame? Anchor;
        public GlobeRender? Globe;
        public double East, North, Agl, MidBuildRadius, MidMinRadius;
        public readonly List<int> TileKeys = new(9);
        public readonly List<ForestTile> Tiles = new(9);
        public List<Instance>[] Lists = null!;
        public int Placed;
        public Task? Worker;
        public bool Uploading;
        public int UploadLayer;
    }

    private sealed class RoadsideJob
    {
        public GlobeRender? Globe;
        public GlobeGeodesy.Frame? Anchor;
        public double East, North, Agl;
        public double MidBuildRadius, MidMinRadius;
        public double NearRadius;
        public double NearLod0Radius;
        public bool ShadowsEnabled;
        public readonly List<int> TileKeys = new(16);
        public readonly Dictionary<int, ForestTile> TileMap = new(16);
        public readonly List<RoadsideBlockData> Blocks = new(16);
        public readonly StructureStreamer.RoadsideExclusionSnapshot Exclusions = new();
        public Task? Worker;
        public bool Uploading;
        public int UploadLayer;
    }

    private readonly Dictionary<int, ForestTileEntry> _catalog = new();
    internal GlobeRender? Globe { get; init; }
    private readonly Dictionary<int, ForestTile> _tiles = new();
    private readonly Dictionary<int, Task<ForestTile?>> _loadingTasks = new();
    private ForestCanopyScratch? _canopyScratch;
    private readonly Queue<int> _loadQueue = new();
    private readonly HashSet<int> _queued = new();
    private readonly List<int> _required = new();
    private readonly List<(double Distance, int Key)> _sorted = new();
    private readonly Dictionary<(int Capacity, bool UseCustomData), float[]> _uploadBufferPool = new();
    private readonly List<Instance>[] _nearLists = new List<Instance>[SpeciesCount * 2];
    private readonly List<Instance>[] _midLists = new List<Instance>[SpeciesCount];
    private readonly ForestLayer[,] _nearLayers = new ForestLayer[SpeciesCount, 2];
    private readonly ForestLayer[] _midLayers = new ForestLayer[SpeciesCount];
    private ForestLayer? _poplarNear0;
    private ForestLayer? _poplarNear1;
    private ForestLayer? _poplarMid;
    private ForestLayer? _shadowBroadleaf;
    private ForestLayer? _shadowConifer;
    private ForestLayer? _shadowPoplar;
    private readonly List<Instance> _poplarNear0List = new(1024);
    private readonly List<Instance> _poplarNear1List = new(2048);
    private readonly List<Instance> _poplarMidList = new(4096);
    private readonly List<Instance> _shadowBroadleafList = new(8192);
    private readonly List<Instance> _shadowConiferList = new(8192);
    private readonly List<Instance> _shadowPoplarList = new(2048);
    private readonly float[] _speciesShadowWidth = new float[SpeciesCount];
    private readonly float[] _speciesShadowHeight = new float[SpeciesCount];
    private ForestAssets? _assets;
    private ITerrainSource _map = null!;
    private CarvedTerrain? _carvedTerrain;
    private WaterwayData? _waterways;
    private WaterMask? _waterMask;
    private StructureStreamer? _structures;
    private string _directory = "";
    private bool _enabled;
    private bool _roadsideEnabled;
    private bool _roadsideDirty;
    private int _lastRoadsideRevision = -1;
    private double _roadsideEast;
    private double _roadsideNorth;
    private double _roadsideAgl;
    private bool _initialised;
    private bool _nearDirty;
    private bool _midDirty;
    private double _focusEast;
    private double _focusNorth;
    private double _focusAltitude;
    private double _agl;
    private double _lastAgl;
    private double _nearEast;
    private double _nearNorth;
    private double _midEast;
    private double _midNorth;
    private int _tileX = int.MinValue;
    private int _tileY;
    private int _nearTotal;
    private int _midTotal;
    private NearJob? _nearJob;
    private MidJob? _midJob;
    private readonly NearJob _nearJobPool = new();
    private readonly MidJob _midJobPool = new();
    private readonly RoadsideJob _roadsideJobPool = new();
    private RoadsideJob? _roadsideJob;
    private long _workFrames;
    private double _worstBuildMs;
    private double _buildMsSum;
    private long _workFrameCount;
    private string? _lastError;
    private ShaderMaterial? _canopyMaterial;
    private ShaderMaterial? _canopyLowlandMaterial;
    private Texture2DArray? _canopyPages;
    private Image? _canopyUploadImage;
    private readonly Vector2I?[] _canopyResidents = new Vector2I?[CanopySide * CanopySide];
    private Task<Image?>? _canopyWorker;
    private ForestTile? _canopyPending;
    private float _canopyStrength;
    private int _canopyVisible;
    private ForestSeason _season = ForestSeason.Summer;
    private ForestWindState _windState = ForestVisualParams.CalmWind;
    private ForestLightingState _lightingState = ForestVisualParams.DaylightLighting;
    private ForestShadowParams _shadowParams;
    private bool _hasShadowParams;
    private bool _shadowsEnabled = true;
    private bool _cliAllowShadows = true;
    private bool _qualityAllowShadows = true;
    private double _detailScale = 1.0;
    private ForestLodRanges _lodRanges = ForestLodModel.ComputeRanges(1.0);
    private double _nearRadius = NearRadius;
    private double _nearLod0Radius = NearLod0Radius;
    private double _midRadius = MidRadius;
    private float _sunElevationDegrees = SkyAtmosphereModel.DefaultMiddayElevationDeg;
    private float _directionalLightEnergy = SkyAtmosphereModel.MiddayLightEnergy;
    private double _windTime = 0.001;

    private static readonly StringName ParamCanopyAutumnAmount = "canopy_autumn_amount";
    private static readonly StringName ParamCanopyWinterAmount = "canopy_winter_amount";
    private static readonly StringName ParamCanopyBroadleafTint = "canopy_broadleaf_tint";
    private static readonly StringName ParamCanopyConiferTint = "canopy_conifer_tint";
    private static readonly StringName ParamCanopyCoarseBroadleafTint = "canopy_coarse_broadleaf_tint";
    private static readonly StringName ParamCanopyCoarseConiferTint = "canopy_coarse_conifer_tint";
    private static readonly StringName ParamCanopyFloorBroadleafTint = "canopy_floor_broadleaf_tint";
    private static readonly StringName ParamCanopyFloorConiferTint = "canopy_floor_conifer_tint";
    private static readonly StringName ParamCanopyBroadleafCovScale = "canopy_broadleaf_cov_scale";
    private static readonly StringName ParamCanopyFloorBroadleafScale = "canopy_floor_broadleaf_scale";
    private static readonly StringName ParamCanopyNightDesat = "canopy_night_desat";
    private static readonly StringName ParamCanopyNightGain = "canopy_night_gain";
    private static readonly StringName ParamCanopyNightTint = "canopy_night_tint";

    internal void SetCanopyMaterial(ShaderMaterial? material, ShaderMaterial? lowlandMaterial = null)
    {
        _canopyMaterial = material;
        _canopyLowlandMaterial = lowlandMaterial;
        ApplySeasonToCanopy();
        ApplyLightingToCanopy();
    }

    private void SetCanopyParam(StringName name, Variant value)
    {
        _canopyMaterial?.SetShaderParameter(name, value);
        _canopyLowlandMaterial?.SetShaderParameter(name, value);
    }

    public void SetSeason(ForestSeason season)
    {
        _season = season;
        _assets?.SetSeason(season);
        ApplySeasonToCanopy();
    }

    public void SetWind(double speedMetresPerSecond, double fromDirectionDegrees, double turbulence)
    {
        _windState = ForestVisualParams.ComputeWind(speedMetresPerSecond, fromDirectionDegrees, turbulence);
        _assets?.SetWind(in _windState);
    }

    public void SetLighting(float sunElevationDegrees, float directionalLightEnergy)
    {
        _sunElevationDegrees = sunElevationDegrees;
        _directionalLightEnergy = directionalLightEnergy;
        _lightingState = ForestVisualParams.ComputeLighting(sunElevationDegrees);
        _assets?.SetLighting(in _lightingState);
        ApplyLightingToCanopy();
        UpdateShadowCasting();
    }

    private VolumetricCloudShadowBinding _volumetricCloudShadow;
    private bool _hasAppliedVolumetricCloudShadow;

    public void SetVolumetricCloudShadowMap(in VolumetricCloudShadowBinding binding, bool force = false)
    {
        if (!force && _hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.IsEffectivelyEqual(in binding))
        {
            return;
        }

        _volumetricCloudShadow = binding;
        _hasAppliedVolumetricCloudShadow = true;
        _assets?.SetVolumetricCloudShadowMap(in binding);
    }

    public void SetShadowsEnabled(bool enabled)
    {
        _shadowsEnabled = enabled;
        UpdateShadowCasting();
    }

    public void SetQualityDetailScale(double detailScale, bool allowShadows)
    {
        double clamped = Math.Clamp(detailScale, 0.25, 2.0);
        bool rangeChanged = Math.Abs(clamped - _detailScale) > 1e-3;
        _detailScale = clamped;
        _lodRanges = ForestLodModel.ComputeRanges(clamped);
        _nearRadius = _lodRanges.NearRadius;
        _nearLod0Radius = _lodRanges.NearLod0Radius;
        _midRadius = _lodRanges.MidRadius;
        _assets?.SetLodRanges(
            (float)_lodRanges.NearFadeStart, (float)_lodRanges.NearFadeEnd,
            (float)_lodRanges.MidHandoverStart, (float)_lodRanges.MidHandoverEnd);
        _qualityAllowShadows = allowShadows;
        SetShadowsEnabled(_cliAllowShadows && _qualityAllowShadows);
        if (rangeChanged && _initialised)
        {
            _nearDirty = true;
            _midDirty = true;
        }
    }

    private void ApplyLightingToCanopy()
    {
        if (_canopyMaterial is null && _canopyLowlandMaterial is null)
        {
            return;
        }

        SetCanopyParam(ParamCanopyNightDesat, _lightingState.CanopyNightDesat);
        SetCanopyParam(ParamCanopyNightGain, _lightingState.CanopyNightGain);
        SetCanopyParam(ParamCanopyNightTint,
            new Vector3(_lightingState.FoliageTintR, _lightingState.FoliageTintG, _lightingState.FoliageTintB));
    }

    private void UpdateShadowCasting()
    {
        ForestShadowParams next = ForestVisualParams.ComputeShadowParams(
            _shadowsEnabled && Enabled, _agl, _directionalLightEnergy);
        if (_hasShadowParams && next == _shadowParams)
        {
            return;
        }

        _shadowParams = next;
        _hasShadowParams = true;
        _assets?.SetShadowParams(in next);
        GeometryInstance3D.ShadowCastingSetting shadowSetting = next.Enabled
            ? GeometryInstance3D.ShadowCastingSetting.ShadowsOnly
            : GeometryInstance3D.ShadowCastingSetting.Off;
        _shadowBroadleaf?.SetShadowCasting(shadowSetting);
        _shadowConifer?.SetShadowCasting(shadowSetting);
        _shadowPoplar?.SetShadowCasting(shadowSetting);
        _shadowRoadBroadleaf?.SetShadowCasting(shadowSetting);
    }

    private void ApplySeasonToCanopy()
    {
        if (_canopyMaterial is null && _canopyLowlandMaterial is null)
        {
            return;
        }

        ForestCanopyAppearance canopy = ForestVisualParams.GetCanopyAppearance(_season);
        SetCanopyParam(ParamCanopyAutumnAmount, canopy.AutumnAmount);
        SetCanopyParam(ParamCanopyWinterAmount, canopy.WinterAmount);
        SetCanopyParam(ParamCanopyBroadleafTint,
            new Vector3(canopy.BroadleafTintR, canopy.BroadleafTintG, canopy.BroadleafTintB));
        SetCanopyParam(ParamCanopyConiferTint,
            new Vector3(canopy.ConiferTintR, canopy.ConiferTintG, canopy.ConiferTintB));
        SetCanopyParam(ParamCanopyCoarseBroadleafTint,
            new Vector3(canopy.CoarseBroadleafTintR, canopy.CoarseBroadleafTintG, canopy.CoarseBroadleafTintB));
        SetCanopyParam(ParamCanopyCoarseConiferTint,
            new Vector3(canopy.CoarseConiferTintR, canopy.CoarseConiferTintG, canopy.CoarseConiferTintB));
        SetCanopyParam(ParamCanopyFloorBroadleafTint,
            new Vector3(canopy.FloorBroadleafTintR, canopy.FloorBroadleafTintG, canopy.FloorBroadleafTintB));
        SetCanopyParam(ParamCanopyFloorConiferTint,
            new Vector3(canopy.FloorConiferTintR, canopy.FloorConiferTintG, canopy.FloorConiferTintB));
        SetCanopyParam(ParamCanopyBroadleafCovScale, canopy.BroadleafCoverageScale);
        SetCanopyParam(ParamCanopyFloorBroadleafScale, canopy.FloorBroadleafWeightScale);
    }

    /// <summary>Toggles LOD debug tinting (cyan = near 3D, magenta = near impostor, amber = mid) for --forest-lod-pair.</summary>
    public void SetLodDebug(bool enabled) => _assets?.SetLodDebug(enabled);

    public override void _ExitTree()
    {
        awaitTaskSafe(_nearJob?.Worker);
        awaitTaskSafe(_midJob?.Worker);
        awaitTaskSafe(_roadsideJob?.Worker);
        try
        {
            _canopyWorker?.GetAwaiter().GetResult();
        }
        catch
        {
        }
        _canopyWorker = null;
        _canopyPending = null;
        _canopyUploadImage?.Dispose();
        _canopyUploadImage = null;
        if (_loadingTasks.Count > 0)
        {
            foreach (Task<ForestTile?> task in _loadingTasks.Values)
            {
                try
                {
                    task.GetAwaiter().GetResult();
                }
                catch
                {
                }
            }
            _loadingTasks.Clear();
        }
        _canopyScratch?.Release();
        _canopyScratch = null;
    }

    private static void awaitTaskSafe(Task? task)
    {
        if (task is null)
        {
            return;
        }

        try
        {
            task.GetAwaiter().GetResult();
        }
        catch
        {
        }
    }

    public bool HasData { get; private set; }
    public bool Enabled => _enabled && HasData;

    /// <summary>
    /// Fast O(1), zero-allocation canopy height query (metres above ground) from
    /// resident 16 m forest tiles. Returns 0 when disabled, unloaded, uncovered,
    /// over water, in an airfield clear zone, or inside an authored landmark precinct.
    /// </summary>
    public double CanopyHeightAt(double eastMeters, double northMeters)
    {
        if (!Enabled || !double.IsFinite(eastMeters) || !double.IsFinite(northMeters))
        {
            return 0.0;
        }

        int tx = TileIndex(eastMeters);
        int ty = TileIndex(northMeters);
        int key = Key(tx, ty);
        ForestTile? tile;
        lock (_tiles)
        {
            if (!_tiles.TryGetValue(key, out tile))
            {
                return 0.0;
            }
        }

        if (tile.Coverage.Length == 0 || tile.MaskWidth <= 0 || tile.MaskHeight <= 0)
        {
            return 0.0;
        }

        int cx = Math.Clamp(
            (int)Math.Floor((eastMeters - tx * (double)TileMeters) / MidCell),
            0, tile.MaskWidth - 1);
        int cy = Math.Clamp(
            (int)Math.Floor((northMeters - ty * (double)TileMeters) / MidCell),
            0, tile.MaskHeight - 1);
        int cell = cy * tile.MaskWidth + cx;
        if (!tile.Covered(cell))
        {
            return 0.0;
        }

        if (Airfield.IsInClearZone(eastMeters, northMeters)
            || _precincts?.Contains(eastMeters, northMeters) == true
            || (_waterMask is not null && _waterMask.ClassAt(eastMeters, northMeters) == WaterClass.Water))
        {
            return 0.0;
        }

        int leaf = tile.LeafAt(cell) & 3;
        return tile.IsSwampCell(cell)
            ? tile.SwampCanopyHeights[leaf]
            : tile.UplandCanopyHeights[leaf];
    }
    public bool RoadsideEnabled => _roadsideEnabled && _poplarMid is not null;
    public int ResidentTiles => _tiles.Count;
    public double ResidentMegabytes { get; private set; }
    public int NearInstances { get; private set; }
    public int MidInstances { get; private set; }
    public int PendingCount => _loadQueue.Count + _loadingTasks.Count
        + (_nearJob is null ? 0 : 1) + (_midJob is null ? 0 : 1)
        + (_canopyWorker is null ? 0 : 1)
        + (_roadsideJob is null && !(RoadsideEnabled && _roadsideDirty) ? 0 : 1);
    public double WorstBuildMilliseconds => _worstBuildMs;
    private LandmarkPrecincts? _precincts;

    public override void _Ready()
    {
        _structures = GetParent().GetNodeOrNull<StructureStreamer>("Structures");
        _precincts = _structures?.Precincts;
    }
    public double AverageBuildMilliseconds =>
        _workFrameCount == 0 ? 0.0 : _buildMsSum / _workFrameCount;
    public long WorkFrames => _workFrames;

    public void Build(
        ITerrainSource map,
        string directory,
        bool enabled,
        bool roadsideEnabled = true,
        WaterMask? waterMask = null,
        bool shadowsEnabled = true)
    {
        _map = map;
        _carvedTerrain = map as CarvedTerrain;
        _waterways = _carvedTerrain?.Waterways;
        _waterMask = waterMask;
        _directory = $"{directory.TrimEnd('/')}/forests";
        _enabled = enabled;
        _roadsideEnabled = enabled && roadsideEnabled;
        _cliAllowShadows = enabled && shadowsEnabled;
        _shadowsEnabled = _cliAllowShadows && _qualityAllowShadows;
        if (!enabled)
        {
            GD.Print("Forests: disabled (--no-forests)");
            return;
        }

        string manifestPath = $"{_directory}/manifest.json";
        if (!FileAccess.FileExists(manifestPath))
        {
            GD.Print("Forests: no bundle for this theatre; legacy OSM trees stay");
            return;
        }

        try
        {
            ForestManifest? manifest = JsonSerializer.Deserialize<ForestManifest>(
                FileAccess.GetFileAsString(manifestPath),
                new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
            if (manifest is null || manifest.Tiles.Length == 0)
            {
                GD.Print("Forests: empty manifest");
                return;
            }

            foreach (ForestTileEntry entry in manifest.Tiles)
            {
                _catalog[Key(entry.X, entry.Y)] = entry;
            }

            _assets = new ForestAssets();
            if (!_assets.Load())
            {
                return;
            }

            for (int i = 0; i < SpeciesCount * 2; i++)
            {
                _nearLists[i] = new List<Instance>(4096);
            }

            for (int i = 0; i < SpeciesCount; i++)
            {
                _midLists[i] = new List<Instance>(16384);
            }

            for (int species = 0; species < SpeciesCount; species++)
            {
                _nearLayers[species, 0] = new ForestLayer(this,
                    $"ForestNear0_{species}", _assets.NearLod0(species)!, 12000,
                    _uploadBufferPool, aabbHalfExtent: 1050.0f);
                // Near impostor ring covers NearFadeStart..MidHandoverEnd with complementary
                // Bayer dither fade from NearLod0 and into Mid.
                _nearLayers[species, 1] = new ForestLayer(this,
                    $"ForestNear1_{species}", _assets.NearImpostor(species)!, MaxNearPerTile,
                    _uploadBufferPool, aabbHalfExtent: 2600.0f);
                _midLayers[species] = new ForestLayer(this,
                    $"ForestMid_{species}", _assets.Mid(species)!, 96000,
                    _uploadBufferPool, aabbHalfExtent: 11000.0f);
            }

            if (_roadsideEnabled
                && _assets.PoplarNearLod0 is { } poplarNear0
                && _assets.PoplarNearImpostor is { } poplarNear1
                && _assets.PoplarMid is { } poplarMid)
            {
                _poplarNear0 = new ForestLayer(this, "RoadsidePoplarNear0", poplarNear0, MaxPoplarNear0,
                    _uploadBufferPool, aabbHalfExtent: 1050.0f);
                _poplarNear1 = new ForestLayer(this, "RoadsidePoplarNear1", poplarNear1, MaxPoplarNear1,
                    _uploadBufferPool, aabbHalfExtent: 2600.0f);
                _poplarMid = new ForestLayer(this, "RoadsidePoplarMid", poplarMid, MaxPoplarMid,
                    _uploadBufferPool, aabbHalfExtent: 9500.0f);
            }

            for (int species = 0; species < SpeciesCount; species++)
            {
                ForestSpecies sp = _assets.Species[species];
                _speciesShadowWidth[species] = sp.CrownWidth * ForestAssets.SpeciesCrownSpreadScale(sp);
                _speciesShadowHeight[species] = sp.Height;
            }

            if (_assets.BroadleafShadowProxy is { } broadShadow
                && _assets.ConiferShadowProxy is { } coniferShadow)
            {
                _shadowBroadleaf = new ForestLayer(this, "ForestShadowBroadleaf", broadShadow, 14000,
                    _uploadBufferPool, aabbHalfExtent: 950.0f, useCustomData: false);
                _shadowConifer = new ForestLayer(this, "ForestShadowConifer", coniferShadow, 14000,
                    _uploadBufferPool, aabbHalfExtent: 950.0f, useCustomData: false);
            }

            if (_roadsideEnabled && _assets.PoplarShadowProxy is { } poplarShadow)
            {
                _shadowPoplar = new ForestLayer(this, "RoadsidePoplarShadow", poplarShadow, MaxPoplarNear0,
                    _uploadBufferPool, aabbHalfExtent: 950.0f, useCustomData: false);
            }
            InitBocageLayers();

            _assets.SetSeason(_season);
            _assets.SetWind(in _windState);
            _assets.SetLighting(in _lightingState);
            _assets.SetLodRanges(
                (float)_lodRanges.NearFadeStart, (float)_lodRanges.NearFadeEnd,
                (float)_lodRanges.MidHandoverStart, (float)_lodRanges.MidHandoverEnd);
            if (_hasAppliedVolumetricCloudShadow && _volumetricCloudShadow.Enabled)
            {
                _assets.SetVolumetricCloudShadowMap(in _volumetricCloudShadow);
            }
            _assets.UpdateWindTime((float)_windTime);
            ApplySeasonToCanopy();
            ApplyLightingToCanopy();

            HasData = true;
            _hasShadowParams = false;
            UpdateShadowCasting();
            GD.Print($"Forests: {_catalog.Count} tiles, 6 species, "
                     + $"near ≤{NearRadius / 1000.0:0} km, mid ≤{MidRadius / 1000.0:0} km"
                     + (RoadsideEnabled ? ", roadside poplars ON" : ", roadside poplars OFF")
                     + (_shadowsEnabled ? ", near shadows ON" : ", near shadows OFF"));
        }
        catch (Exception error)
        {
            GD.PushError($"Forest manifest failed: {error.Message}");
        }
    }

    public void Prewarm(double east, double north, double altitude)
    {
        if (!Enabled)
        {
            return;
        }

        _focusEast = east;
        _focusNorth = north;
        _focusAltitude = altitude;
        _agl = Math.Max(0.0, altitude - _map.HeightAt(east, north));
        _lastAgl = _agl;
        UpdateShadowCasting();
        _tileX = TileIndex(east);
        _tileY = TileIndex(north);
        _initialised = true;
        QueueRequiredTiles();
        foreach (int key in _required)
        {
            LoadTileSync(key);
        }

        UpdateCanopyStrength();
        if (_canopyMaterial is not null && EnsureCanopyPages())
        {
            foreach (int key in _required)
            {
                if (!_tiles.TryGetValue(key, out ForestTile? tile) || !NeedsCanopyPage(tile))
                {
                    continue;
                }

                // At high AGL build the whole 3x3 window synchronously; at low AGL build
                // the focus tile (and adjacent tiles within 6 km) so frame 0 already has
                // under-canopy forest floor darkening, streaming outer tiles off-thread.
                if (_canopyStrength <= 0.0f)
                {
                    double tileMinE = tile.X * (double)TileMeters;
                    double tileMinN = tile.Y * (double)TileMeters;
                    double dx = Math.Max(0.0, Math.Max(tileMinE - _focusEast, _focusEast - (tileMinE + TileMeters)));
                    double dn = Math.Max(0.0, Math.Max(tileMinN - _focusNorth, _focusNorth - (tileMinN + TileMeters)));
                    if (dx * dx + dn * dn > 6000.0 * 6000.0)
                    {
                        continue;
                    }
                }

                ForestCanopyScratch scratch = _canopyScratch ??= new ForestCanopyScratch();
                Image uploadImg = _canopyUploadImage ??= Image.CreateEmpty(
                    CanopyPixels, CanopyPixels, false, Image.Format.Rg8);
                Image? page = BuildCanopyPage(tile, scratch, uploadImg);
                tile.CanopyPageFailed = page is null;
                if (page is not null)
                    UploadCanopyPage(tile, page);
            }
            UpdateCanopyWindow();
        }

        _nearDirty = true;
        _midDirty = true;
        // Build the first near and mid sets on the loading screen, not in the
        // first frames: this removes the one-time JIT/upload spike from the
        // telemetry worst-step number and gives the flight a full forest.
        StartNearJob(synchronous: true);
        while (_nearJob is not null)
        {
            StepNear(long.MaxValue);
        }

        if (_midJob is null && _midDirty)
        {
            StartMidJob(synchronous: true);
        }

        while (_midJob is not null)
        {
            StepMid(long.MaxValue);
        }

        if (RoadsideEnabled)
        {
            StartRoadsideJob(synchronous: true);
            while (_roadsideJob is not null)
            {
                StepRoadside(long.MaxValue);
            }
        }
    }

    public void SetFocus(double east, double north, double altitude)
    {
        if (!Enabled)
        {
            return;
        }

        _focusEast = east;
        _focusNorth = north;
        _focusAltitude = altitude;
        double agl = Math.Max(0.0, altitude - _map.HeightAt(east, north));
        if (_initialised && Math.Abs(agl - _lastAgl) > 400.0)
        {
            _nearDirty = true;
            _midDirty = true;
        }

        _agl = agl;
        UpdateCanopyStrength();
        UpdateShadowCasting();
        _lastAgl = agl;
        int tileX = TileIndex(east);
        int tileY = TileIndex(north);
        bool tileChanged = !_initialised || tileX != _tileX || tileY != _tileY;
        if (tileChanged)
        {
            _tileX = tileX;
            _tileY = tileY;
            _initialised = true;
            QueueRequiredTiles();
            _midDirty = true;
            _nearDirty = true;
            _roadsideDirty = RoadsideEnabled;
        }
        else
        {
            if (DistanceSquared(east, north, _nearEast, _nearNorth)
                > NearRefocus * NearRefocus)
            {
                _nearDirty = true;
            }

            if (DistanceSquared(east, north, _midEast, _midNorth)
                > MidRefocus * MidRefocus)
            {
                _midDirty = true;
            }

            if (RoadsideEnabled
                && (DistanceSquared(east, north, _roadsideEast, _roadsideNorth)
                    > NearRefocus * NearRefocus
                    || Math.Abs(_agl - _roadsideAgl) > 400.0))
            {
                _roadsideDirty = true;
            }
        }

        if (_nearJob is null && _midJob is null && _roadsideJob is null
            && _loadQueue.Count == 0 && _loadingTasks.Count == 0)
        {
            TryStartJobs();
        }
    }

    public override void _Process(double delta)
    {
        if (!Enabled)
        {
            return;
        }

        _windTime += delta * _windState.GustFrequency;
        _assets?.UpdateWindTime((float)_windTime);

        PollLoads();
        StartLoads();
        _frameBudgetMs = StreamBudget.Clamp(WorkBudgetMs);
        long start = Stopwatch.GetTimestamp();
        if (_canopyMaterial is not null && _frameBudgetMs >= 0.5)
        {
            if (StepCanopy())
            {
                RecordWork(start);
                return;
            }
        }
        if (RoadsideEnabled && _structures is not null
            && _structures.RoadsideRevision != _lastRoadsideRevision)
        {
            _roadsideDirty = true;
        }

        if (_frameBudgetMs < 0.25)
        {
            return;
        }

        if (_loadQueue.Count == 0 && _loadingTasks.Count == 0
            && _nearJob is null && _midJob is null)
        {
            TryStartJobs();
        }

        if (RoadsideEnabled && _roadsideDirty && _nearJob is null && _midJob is null
            && _roadsideJob is null && StreamBudget.RemainingMilliseconds >= 0.3)
        {
            StartRoadsideJob();
        }

        if (RoadsideEnabled && _structures is not null
            && _structures.RoadsideRevision != _lastRoadsideRevision)
        {
            _roadsideDirty = true;
        }

        bool worked = false;
        if (_nearJob is not null)
        {
            worked = StepNear(start);
        }
        else if (_midJob is not null)
        {
            worked = StepMid(start);
        }
        else if (_roadsideJob is not null)
        {
            worked = StepRoadside(start);
        }

        if (worked)
            RecordWork(start);
    }

    private void RecordWork(long start)
    {
        double milliseconds = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        StreamBudget.Consume(milliseconds);
        PerfTrace.AddForest(milliseconds);
        _workFrames++;
        _workFrameCount++;
        _buildMsSum += milliseconds;
        _worstBuildMs = Math.Max(_worstBuildMs, milliseconds);
    }

    private void TryStartJobs()
    {
        if (_nearDirty)
        {
            StartNearJob();
        }
        else if (_midDirty)
        {
            StartMidJob();
        }
        else if (RoadsideEnabled && _roadsideDirty && _roadsideJob is null)
        {
            StartRoadsideJob();
        }
    }

    private void QueueRequiredTiles()
    {
        _required.Clear();
        _requiredSet.Clear();
        for (int dy = -1; dy <= 1; dy++)
        {
            for (int dx = -1; dx <= 1; dx++)
            {
                int key = Key(_tileX + dx, _tileY + dy);
                if (_catalog.ContainsKey(key) && _requiredSet.Add(key))
                {
                    _required.Add(key);
                }
            }
        }

        _sorted.Clear();
        foreach (int key in _required)
        {
            ForestTileEntry entry = _catalog[key];
            double east = (entry.X + 0.5) * TileMeters;
            double north = (entry.Y + 0.5) * TileMeters;
            _sorted.Add((DistanceSquared(east, north, _focusEast, _focusNorth), key));
        }

        _sorted.Sort((a, b) => a.Distance.CompareTo(b.Distance));
        _required.Clear();
        foreach ((_, int key) in _sorted)
        {
            _required.Add(key);
            if (!_tiles.ContainsKey(key) && !_loadingTasks.ContainsKey(key)
                && _queued.Add(key))
            {
                _loadQueue.Enqueue(key);
            }
        }

        _keepSet.Clear();
        foreach (int key in _required)
        {
            _keepSet.Add(key);
        }
        if (_nearJob is not null)
        {
            foreach (int key in _nearJob.TileKeys)
            {
                _keepSet.Add(key);
            }
        }

        if (_midJob is not null)
        {
            foreach (int key in _midJob.TileKeys)
            {
                _keepSet.Add(key);
            }
        }

        if (_roadsideJob is not null)
        {
            foreach (int key in _roadsideJob.TileKeys)
            {
                _keepSet.Add(key);
            }
        }

        _staleList.Clear();
        lock (_tiles)
        {
            foreach (int key in _tiles.Keys)
            {
                if (!_keepSet.Contains(key))
                {
                    _staleList.Add(key);
                }
            }

            foreach (int key in _staleList)
            {
                _tiles.Remove(key);
            }
        }
        UpdateCanopyWindow();

        if (_staleList.Count > 0)
        {
            RecomputeResidentMegabytes();
        }
    }

    private static int CanopySlot(ForestTile tile) =>
        Mathf.PosMod(tile.X, CanopySide) + CanopySide * Mathf.PosMod(tile.Y, CanopySide);

    private bool NeedsCanopyPage(ForestTile tile) => !tile.CanopyPageFailed
        && _canopyResidents[CanopySlot(tile)] != new Vector2I(tile.X, tile.Y);

    private bool InCanopyWindow(int x, int y) =>
        Math.Abs(x - _tileX) <= 1 && Math.Abs(y - _tileY) <= 1;

    private float _understoryStrength = -1.0f;

    private void UpdateCanopyStrength()
    {
        if (_canopyMaterial is null)
            return;
        float strength = Mathf.SmoothStep(700.0f, 1000.0f, (float)_agl);
        float understory = 1.0f - strength;
        if (strength != _canopyStrength)
        {
            _canopyStrength = strength;
            SetCanopyParam(ForestAssets.ParamForestPageStrength, strength);
        }
        if (understory != _understoryStrength)
        {
            _understoryStrength = understory;
            SetCanopyParam(ForestAssets.ParamForestUnderstoryStrength, understory);
        }
    }

    private void UpdateCanopyWindow()
    {
        if (_canopyPages is null || _canopyMaterial is null)
            return;
        int visible = 0;
        for (int i = 0; i < _canopyResidents.Length; i++)
        {
            if (_canopyResidents[i] is { } tile && InCanopyWindow(tile.X, tile.Y))
                visible |= 1 << i;
        }
        SetCanopyParam(ForestAssets.ParamForestPageCenter, new Vector2(_tileX, _tileY));
        if (visible != _canopyVisible)
        {
            _canopyVisible = visible;
            SetCanopyParam(ForestAssets.ParamForestPageVisible, visible);
        }
    }

    private bool EnsureCanopyPages()
    {
        if (_canopyPages is not null)
            return true;
        using var empty = Image.CreateEmpty(CanopyPixels, CanopyPixels, true, Image.Format.Rg8);
        var layers = new Godot.Collections.Array<Image>();
        for (int i = 0; i < _canopyResidents.Length; i++)
            layers.Add(empty);
        var pages = new Texture2DArray();
        Error error = pages.CreateFromImages(layers);
        if (error != Error.Ok)
        {
            GD.PushError($"Forests: cannot allocate canopy pages: {error}");
            pages.Dispose();
            _canopyMaterial = null;
            _canopyLowlandMaterial = null;
            return false;
        }
        _canopyPages = pages;
        SetCanopyParam(ForestAssets.ParamForestPages, pages);
        return true;
    }

    private bool StepCanopy()
    {
        if (_canopyWorker is { } worker)
        {
            if (!worker.IsCompleted)
                return false;
            Image? page = worker.GetAwaiter().GetResult();
            ForestTile tile = _canopyPending!;
            _canopyWorker = null;
            _canopyPending = null;
            tile.CanopyPageFailed = page is null;
            if (page is not null && InCanopyWindow(tile.X, tile.Y) && EnsureCanopyPages())
            {
                UploadCanopyPage(tile, page);
                UpdateCanopyWindow();
            }
            return true;
        }

        foreach (int key in _required)
        {
            if (!_tiles.TryGetValue(key, out ForestTile? tile) || !NeedsCanopyPage(tile))
                continue;
            _canopyPending = tile;
            ForestCanopyScratch scratch = _canopyScratch ??= new ForestCanopyScratch();
            Image uploadImg = _canopyUploadImage ??= Image.CreateEmpty(
                CanopyPixels, CanopyPixels, false, Image.Format.Rg8);
            _canopyWorker = Task.Run(() => BuildCanopyPage(tile, scratch, uploadImg));
            return true;
        }
        return false;
    }

    private void UploadCanopyPage(ForestTile tile, Image page)
    {
        int slot = CanopySlot(tile);
        _canopyPages!.UpdateLayer(page, slot);
        _canopyResidents[slot] = new Vector2I(tile.X, tile.Y);
    }

    private static Image? BuildCanopyPage(
        ForestTile tile,
        ForestCanopyScratch scratch,
        Image uploadImg)
    {
        byte[] data = ForestTileCodec.RasterizeCanopy(tile, scratch);
        uploadImg.SetData(CanopyPixels, CanopyPixels, false, Image.Format.Rg8, data);
        Error error = uploadImg.GenerateMipmaps();
        if (error != Error.Ok)
        {
            GD.PushWarning($"Forests: cannot mipmap canopy tile {tile.X},{tile.Y}: {error}");
            return null;
        }
        return uploadImg;
    }

    private void StartLoads()
    {
        if (_loadingTasks.Count >= 1 || _loadQueue.Count == 0 || StreamBudget.RemainingMilliseconds < 0.3)
        {
            return;
        }

        while (_loadingTasks.Count < 1 && _loadQueue.Count > 0)
        {
            int key = _loadQueue.Dequeue();
            _queued.Remove(key);
            if (_tiles.ContainsKey(key) || _loadingTasks.ContainsKey(key))
            {
                continue;
            }

            if (!_catalog.TryGetValue(key, out ForestTileEntry? entry))
            {
                continue;
            }

            string path = $"{_directory}/tiles/{entry.File}";
            string globalPath = ProjectSettings.GlobalizePath(path);
            ForestTileEntry localEntry = entry;
            if (File.Exists(globalPath))
            {
                _loadingTasks[key] = Task.Run(() =>
                    ForestTileCodec.DecodeFromFile(localEntry.X, localEntry.Y, globalPath));
                break;
            }

            byte[] bytes;
            try
            {
                bytes = FileAccess.GetFileAsBytes(path);
            }
            catch (Exception error)
            {
                ReportError($"Forest tile read failed {path}: {error.Message}");
                continue;
            }

            if (bytes.Length == 0)
            {
                ReportError($"Forest tile missing: {path}");
                continue;
            }

            _loadingTasks[key] = Task.Run(() =>
                ForestTileCodec.DecodeFromCompressedBytes(localEntry.X, localEntry.Y, bytes));
            break;
        }
    }

    private void PollLoads()
    {
        if (_loadingTasks.Count == 0)
        {
            return;
        }

        _completed.Clear();
        foreach ((int key, Task<ForestTile?> task) in _loadingTasks)
        {
            if (task.IsCompleted)
            {
                _completed.Add(key);
                if (task.Status == TaskStatus.RanToCompletion && task.Result is not null)
                {
                    lock (_tiles)
                    {
                        _tiles[key] = task.Result;
                    }
                    RecomputeResidentMegabytes();
                    if (RoadsideEnabled)
                    {
                        _roadsideDirty = true;
                    }
                }
                else if (task.Exception is not null)
                {
                    ReportError($"Forest tile decode failed: "
                        + task.Exception.GetBaseException().Message);
                }
            }
        }

        foreach (int key in _completed)
        {
            _loadingTasks.Remove(key);
        }
    }

    private void LoadTileSync(int key)
    {
        if (_tiles.ContainsKey(key) || !_catalog.TryGetValue(key, out ForestTileEntry? entry))
        {
            return;
        }

        string path = $"{_directory}/tiles/{entry.File}";
        string globalPath = ProjectSettings.GlobalizePath(path);
        ForestTile? tile;
        if (File.Exists(globalPath))
        {
            tile = ForestTileCodec.DecodeFromFile(entry.X, entry.Y, globalPath);
        }
        else
        {
            byte[] bytes = FileAccess.GetFileAsBytes(path);
            if (bytes.Length == 0)
            {
                ReportError($"Forest tile missing: {path}");
                return;
            }

            tile = ForestTileCodec.DecodeFromCompressedBytes(entry.X, entry.Y, bytes);
        }
        if (tile is not null)
        {
            lock (_tiles)
            {
                _tiles[key] = tile;
            }
            RecomputeResidentMegabytes();
        }
    }

    private void RecomputeResidentMegabytes()
    {
        double megabytes = 0.0;
        foreach (ForestTile tile in _tiles.Values)
        {
            megabytes += tile.Bytes / (1024.0 * 1024.0);
        }

        ResidentMegabytes = megabytes;
    }

    private void StartNearJob(bool synchronous = false)
    {
        if (!Enabled)
        {
            return;
        }

        NearJob job = _nearJobPool;
        job.Lists = _nearLists;
        job.East = _focusEast;
        job.North = _focusNorth;
        job.Agl = _agl;
        job.NearRadius = ForestLodModel.ComputeEffectiveNearRadius(in _lodRanges, _agl);
        job.NearLod0Radius = _nearLod0Radius;
        job.ShadowsEnabled = _shadowsEnabled;
        job.Globe = Globe;
        job.Anchor = Globe?.UnitAt(_focusEast, _focusNorth).Basis;
        job.Placed = 0;
        job.Worker = null;
        job.Uploading = false;
        job.UploadLayer = 0;
        job.TileKeys.Clear();
        job.Tiles.Clear();

        // Above 2 km the ground is more than 2 km away: the near meshes would be
        // sub-pixel, so the canopy layer carries the forest and the near set is
        // cleared. Between 1.5 and 2 km the jobs thin by distance/altitude.
        if (_agl <= 2000.0)
        {
            lock (_tiles)
            {
                foreach (int key in _required)
                {
                    if (_tiles.TryGetValue(key, out ForestTile? tile))
                    {
                        job.TileKeys.Add(key);
                        job.Tiles.Add(tile);
                    }
                }
            }
        }

        for (int i = 0; i < SpeciesCount * 2; i++)
        {
            job.Lists[i].Clear();
        }

        _shadowBroadleafList.Clear();
        _shadowConiferList.Clear();

        _nearJob = job;
        _nearDirty = false;
        _nearEast = _focusEast;
        _nearNorth = _focusNorth;
        _nearTotal = 0;

        if (synchronous)
        {
            BuildNearInstances(job);
            job.Uploading = true;
            job.UploadLayer = 0;
        }
        else
        {
            job.Worker = Task.Run(() => BuildNearInstances(job));
        }
    }

    private void StartMidJob(bool synchronous = false)
    {
        if (!Enabled)
        {
            return;
        }

        double midRadius = _agl < 450.0 ? Math.Min(6000.0, _midRadius) : _midRadius;
        MidJob job = _midJobPool;
        job.Lists = _midLists;
        job.East = _focusEast;
        job.North = _focusNorth;
        job.Agl = _agl;
        job.MidBuildRadius = midRadius + 200.0;
        job.MidMinRadius = ForestLodModel.ComputeEffectiveMidMinRadius(in _lodRanges, _agl);
        job.Globe = Globe;
        job.Anchor = Globe?.UnitAt(_focusEast, _focusNorth).Basis;
        job.Placed = 0;
        job.Worker = null;
        job.Uploading = false;
        job.UploadLayer = 0;
        job.TileKeys.Clear();
        job.Tiles.Clear();

        if (_agl <= 2000.0)
        {
            lock (_tiles)
            {
                foreach (int key in _required)
                {
                    if (_tiles.TryGetValue(key, out ForestTile? tile))
                    {
                        job.TileKeys.Add(key);
                        job.Tiles.Add(tile);
                    }
                }
            }
        }

        for (int i = 0; i < SpeciesCount; i++)
        {
            job.Lists[i].Clear();
        }

        _midJob = job;
        _midDirty = false;
        _midEast = _focusEast;
        _midNorth = _focusNorth;
        _midTotal = 0;
        _assets?.SetMidFarFade((float)midRadius);

        if (synchronous)
        {
            BuildMidInstances(job);
            job.Uploading = true;
            job.UploadLayer = 0;
        }
        else
        {
            job.Worker = Task.Run(() => BuildMidInstances(job));
        }
    }

    private bool StepNear(long start)
    {
        NearJob job = _nearJob!;
        if (job.Worker is { } worker)
        {
            if (!worker.IsCompleted)
            {
                return false;
            }

            try
            {
                worker.GetAwaiter().GetResult();
            }
            catch (Exception ex)
            {
                ReportError($"Near forest worker failed: {ex.GetBaseException().Message}");
                job.Worker = null;
                _nearJob = null;
                return true;
            }

            job.Worker = null;
            job.Uploading = true;
            job.UploadLayer = 0;
        }

        _nearTotal = job.Placed;
        StepNearUpload(job, start);
        return true;
    }

    private void BuildNearInstances(NearJob job)
    {
        double nearRadiusSq = job.NearRadius * job.NearRadius;
        for (int tIdx = 0; tIdx < job.Tiles.Count; tIdx++)
        {
            if (job.Placed >= MaxNearTotal)
            {
                return;
            }

            ForestTile tile = job.Tiles[tIdx];
            int tilePlaced = 0;
            double tileEast = tile.X * (double)TileMeters;
            double tileNorth = tile.Y * (double)TileMeters;
            double focusLocalE = job.East - tileEast;
            double focusLocalN = job.North - tileNorth;
            if (focusLocalE + job.NearRadius < 0.0 || focusLocalE - job.NearRadius > TileMeters
                || focusLocalN + job.NearRadius < 0.0 || focusLocalN - job.NearRadius > TileMeters)
            {
                continue;
            }

            ForestTileCodec.EnsureEdgeIndices(tile);
            int originGx = (int)Math.Floor((focusLocalE - job.NearRadius) / NearSpacing) - 1;
            int originGy = (int)Math.Floor((focusLocalN - job.NearRadius) / NearSpacing) - 1;
            Array.Clear(job.CellClaimed);

            for (int pIdx = 0; pIdx < tile.Polygons.Length; pIdx++)
            {
                if (tilePlaced >= MaxNearPerTile || job.Placed >= MaxNearTotal)
                {
                    break;
                }

                ref readonly ForestPolygon polygon = ref tile.Polygons[pIdx];
                double minE = Math.Max(polygon.MinX, focusLocalE - job.NearRadius);
                double maxE = Math.Min(polygon.MaxX, focusLocalE + job.NearRadius);
                double minN = Math.Max(polygon.MinY, focusLocalN - job.NearRadius);
                double maxN = Math.Min(polygon.MaxY, focusLocalN + job.NearRadius);
                if (minE > maxE || minN > maxN)
                {
                    continue;
                }

                int startX = (int)Math.Ceiling(minE / NearSpacing);
                int endX = (int)Math.Floor(maxE / NearSpacing);
                int startY = (int)Math.Ceiling(minN / NearSpacing);
                int endY = (int)Math.Floor(maxN / NearSpacing);

                for (int gridY = startY; gridY <= endY; gridY++)
                {
                    int oy = gridY - originGy;
                    for (int gridX = startX; gridX <= endX; gridX++)
                    {
                        int ox = gridX - originGx;
                        int bitIdx = (uint)ox < NearCellGridSide && (uint)oy < NearCellGridSide
                            ? oy * NearCellGridSide + ox
                            : -1;
                        if (bitIdx >= 0 && (job.CellClaimed[bitIdx >> 6] & (1UL << (bitIdx & 63))) != 0)
                        {
                            continue;
                        }

                        double jitterE = (HashRange(tile.X, tile.Y, 0,
                            gridX, gridY, 1) - 0.5) * ForestNearThinning.JitterSpanMeters;
                        double jitterN = (HashRange(tile.X, tile.Y, 0,
                            gridX, gridY, 2) - 0.5) * ForestNearThinning.JitterSpanMeters;
                        double localE = gridX * NearSpacing + jitterE;
                        double localN = gridY * NearSpacing + jitterN;
                        double east = tileEast + localE;
                        double north = tileNorth + localN;
                        double distanceSquared = DistanceSquared(
                            east, north, job.East, job.North);
                        if (distanceSquared > nearRadiusSq)
                        {
                            continue;
                        }

                        double distance = Math.Sqrt(distanceSquared);
                        uint thin = Hash(tile.X, tile.Y, 0, gridX, gridY, 7);
                        if (ForestNearThinning.ShouldSkip(distance, thin))
                        {
                            continue;
                        }

                        if (polygon.IsSwamp
                            && ForestSwampRules.ShouldSkipForSwampDensity(
                                Hash(tile.X, tile.Y, pIdx, gridX, gridY,
                                    ForestSwampRules.DensitySalt)))
                        {
                            continue;
                        }

                        if (!ForestTileCodec.PointInPolygon(tile, in polygon, localE, localN)
                            || Airfield.IsInClearZone(east, north)
                            || _precincts?.Contains(east, north) == true)
                        {
                            continue;
                        }

                        if (bitIdx >= 0)
                        {
                            job.CellClaimed[bitIdx >> 6] |= 1UL << (bitIdx & 63);
                        }

                        int species = ForestTileCodec.PickSpecies(in polygon,
                            Hash(tile.X, tile.Y, pIdx, gridX, gridY, 3));
                        bool wantLod0 = distance <= job.NearLod0Radius;
                        bool wantImpostor = distance >= NearImpostorMinRadius;
                        if (!wantLod0 && !wantImpostor)
                        {
                            continue;
                        }

                        float scale = 0.88f + 0.36f
                            * HashRange(tile.X, tile.Y, pIdx, gridX, gridY, 4);
                        if (polygon.IsSwamp)
                        {
                            scale *= ForestSwampRules.ScaleFactor;
                        }
                        float yaw = Mathf.Tau
                            * HashRange(tile.X, tile.Y, pIdx, gridX, gridY, 5);
                        float ground = (float)_map.HeightAt(east, north);
                        var basis = Basis.Identity.Rotated(Vector3.Up, yaw)
                            .Scaled(new Vector3(scale, scale, scale));
                        var instance = new Instance
                        {
                            Transform = TreeTransform(job.Globe, job.Anchor, east, north, ground, basis),
                            Custom = new Color(
                                HashRange(tile.X, tile.Y, pIdx, gridX, gridY, 6),
                                ForestVisualParams.IsDeciduousSpecies(species) ? 1.0f : 0.0f,
                                species / (float)SpeciesCount,
                                0.0f),
                        };

                        bool placedAny = false;
                        if (wantLod0)
                        {
                            List<Instance> list0 = job.Lists[species * 2];
                            if (list0.Count < _nearLayers[species, 0].Capacity)
                            {
                                list0.Add(instance);
                                placedAny = true;
                                if (job.ShadowsEnabled && distance <= ForestVisualParams.DefaultShadowCullDistanceMeters + NearRefocus)
                                {
                                    float sw = _speciesShadowWidth[species] * scale;
                                    float sh = _speciesShadowHeight[species] * scale;
                                    var shadowBasis = Basis.Identity.Rotated(Vector3.Up, yaw)
                                        .Scaled(new Vector3(sw, sh, sw));
                                    var shadowInst = new Instance
                                    {
                                        Transform = TreeTransform(job.Globe, job.Anchor, east, north, ground, shadowBasis),
                                    };
                                    if (species is 2 or 4)
                                    {
                                        if (_shadowConifer is not null && _shadowConiferList.Count < _shadowConifer.Capacity)
                                        {
                                            _shadowConiferList.Add(shadowInst);
                                        }
                                    }
                                    else if (_shadowBroadleaf is not null && _shadowBroadleafList.Count < _shadowBroadleaf.Capacity)
                                    {
                                        _shadowBroadleafList.Add(shadowInst);
                                    }
                                }
                            }
                        }

                        if (wantImpostor)
                        {
                            List<Instance> list1 = job.Lists[species * 2 + 1];
                            if (list1.Count < _nearLayers[species, 1].Capacity)
                            {
                                list1.Add(instance);
                                placedAny = true;
                            }
                        }

                        if (!placedAny)
                        {
                            continue;
                        }

                        job.Placed++;
                        tilePlaced++;
                        if (job.Placed >= MaxNearTotal || tilePlaced >= MaxNearPerTile)
                        {
                            break;
                        }
                    }

                    if (tilePlaced >= MaxNearPerTile || job.Placed >= MaxNearTotal)
                    {
                        break;
                    }
                }
            }
        }
    }

    private void StepNearUpload(NearJob job, long start)
    {
        int totalLayers = SpeciesCount * 2 + (_shadowBroadleaf is not null ? 2 : 0);
        int bulkUploads = 0;
        while (job.UploadLayer < totalLayers)
        {
            ForestLayer layer;
            List<Instance> list;
            if (job.UploadLayer < SpeciesCount * 2)
            {
                int species = job.UploadLayer / 2;
                int lod = job.UploadLayer % 2;
                layer = _nearLayers[species, lod];
                list = job.Lists[job.UploadLayer];
            }
            else if (job.UploadLayer == SpeciesCount * 2)
            {
                layer = _shadowBroadleaf!;
                list = _shadowBroadleafList;
            }
            else
            {
                layer = _shadowConifer!;
                list = _shadowConiferList;
            }

            int buffer = layer.Inactive;
            BeginUpload(layer, buffer, job.East, job.North);
            layer.WriteBulk(buffer, list);
            job.UploadLayer++;
            if (list.Count > 0 && (list.Count > 512 || layer.Capacity >= 16384))
            {
                bulkUploads++;
            }

            if (start != long.MaxValue
                && job.UploadLayer < totalLayers
                && (bulkUploads >= 1 || (list.Count > 0 && Exceeded(start))))
            {
                return;
            }
        }

        NearInstances = SumNearInstances();
        _nearJob = null;
        if (_midDirty && !Exceeded(start))
        {
            StartMidJob(synchronous: start == long.MaxValue);
        }
    }

    private bool StepMid(long start)
    {
        MidJob job = _midJob!;
        if (job.Worker is { } worker)
        {
            if (!worker.IsCompleted)
            {
                return false;
            }

            try
            {
                worker.GetAwaiter().GetResult();
            }
            catch (Exception ex)
            {
                ReportError($"Mid forest worker failed: {ex.GetBaseException().Message}");
                job.Worker = null;
                _midJob = null;
                return true;
            }

            job.Worker = null;
            job.Uploading = true;
            job.UploadLayer = 0;
        }

        _midTotal = job.Placed;
        StepMidUpload(job, start);
        return true;
    }

    private void BuildMidInstances(MidJob job)
    {
        double midBuildRadius = job.MidBuildRadius;
        double midBuildRadiusSq = midBuildRadius * midBuildRadius;
        double midMinRadiusSq = job.MidMinRadius * job.MidMinRadius;

        for (int tIdx = 0; tIdx < job.Tiles.Count; tIdx++)
        {
            if (job.Placed >= MaxMidTotal)
            {
                return;
            }

            ForestTile tile = job.Tiles[tIdx];
            double tileEast = tile.X * (double)TileMeters;
            double tileNorth = tile.Y * (double)TileMeters;
            double localE = job.East - tileEast;
            double localN = job.North - tileNorth;
            if (localE + midBuildRadius < 0 || localE - midBuildRadius > TileMeters
                || localN + midBuildRadius < 0 || localN - midBuildRadius > TileMeters)
            {
                continue;
            }

            int minCx = Math.Clamp((int)Math.Floor((localE - midBuildRadius) / MidCell), 0, tile.MaskWidth - 1);
            int maxCx = Math.Clamp((int)Math.Ceiling((localE + midBuildRadius) / MidCell), 0, tile.MaskWidth - 1);
            int minCy = Math.Clamp((int)Math.Floor((localN - midBuildRadius) / MidCell), 0, tile.MaskHeight - 1);
            int maxCy = Math.Clamp((int)Math.Ceiling((localN + midBuildRadius) / MidCell), 0, tile.MaskHeight - 1);

            for (int cy = minCy; cy <= maxCy; cy++)
            {
                int rowOffset = cy * tile.MaskWidth;
                for (int cx = minCx; cx <= maxCx; cx++)
                {
                    int cell = rowOffset + cx;
                    if (!tile.Covered(cell))
                    {
                        continue;
                    }

                    double east = tileEast
                        + (cx + 0.5 + (HashRange(tile.X, tile.Y, cell, 0, 0, 11) - 0.5) * 0.75) * MidCell;
                    double north = tileNorth
                        + (cy + 0.5 + (HashRange(tile.X, tile.Y, cell, 0, 0, 12) - 0.5) * 0.75) * MidCell;
                    double distanceSquared = DistanceSquared(east, north, job.East, job.North);
                    if (distanceSquared < midMinRadiusSq
                        || distanceSquared > midBuildRadiusSq
                        || Airfield.IsInClearZone(east, north)
                        || _precincts?.Contains(east, north) == true)
                    {
                        continue;
                    }

                    double distance = Math.Sqrt(distanceSquared);
                    if (ForestMidThinning.ShouldSkip(tile.X, tile.Y, cx, cy, distance, job.Agl))
                    {
                        continue;
                    }

                    bool isSwampCell = tile.IsSwampCell(cell);
                    if (isSwampCell
                        && ForestSwampRules.ShouldSkipForSwampDensity(
                            Hash(tile.X, tile.Y, cell, 0, 0, ForestSwampRules.DensitySalt)))
                    {
                        continue;
                    }

                    uint speciesHash = Hash(tile.X, tile.Y, cell, 0, 0, 13);
                    int species = isSwampCell
                        ? ForestSwampRules.MidSwampSpecies(tile.LeafAt(cell), speciesHash)
                        : MidSpecies(tile, tile.LeafAt(cell), speciesHash);
                    List<Instance> list = job.Lists[species];
                    if (list.Count >= _midLayers[species].Capacity)
                    {
                        continue;
                    }

                    float scale = 0.88f + 0.36f
                        * HashRange(tile.X, tile.Y, cell, 0, 0, 14);
                    if (isSwampCell)
                    {
                        scale *= ForestSwampRules.ScaleFactor;
                    }
                    float farFill = distance > 3800.0 ? 1.16f : (distance > 2700.0 ? 1.07f : 1.0f);
                    float yaw = Mathf.Tau * HashRange(tile.X, tile.Y, cell, 0, 0, 15);
                    float ground = (float)_map.HeightAt(east, north);
                    var basis = Basis.Identity.Rotated(Vector3.Up, yaw)
                        .Scaled(new Vector3(scale * farFill, scale, scale * farFill));
                    list.Add(new Instance
                    {
                        Transform = TreeTransform(job.Globe, job.Anchor, east, north, ground, basis),
                        Custom = new Color(
                            HashRange(tile.X, tile.Y, cell, 0, 0, 16),
                            ForestVisualParams.IsDeciduousSpecies(species) ? 1.0f : 0.0f,
                            species / (float)SpeciesCount,
                            0.0f),
                    });
                    job.Placed++;
                    if (job.Placed >= MaxMidTotal)
                    {
                        return;
                    }
                }
            }
        }
    }

    private void StepMidUpload(MidJob job, long start)
    {
        int bulkUploads = 0;
        while (job.UploadLayer < SpeciesCount)
        {
            ForestLayer layer = _midLayers[job.UploadLayer];
            List<Instance> list = job.Lists[job.UploadLayer];
            int buffer = layer.Inactive;
            BeginUpload(layer, buffer, job.East, job.North);
            layer.WriteBulk(buffer, list);
            job.UploadLayer++;
            if (list.Count > 0 && (list.Count > 512 || layer.Capacity >= 16384))
            {
                bulkUploads++;
            }

            if (start != long.MaxValue
                && job.UploadLayer < SpeciesCount
                && (bulkUploads >= 1 || (list.Count > 0 && Exceeded(start))))
            {
                return;
            }
        }

        MidInstances = SumMidInstances();
        _midJob = null;
    }

    private static Transform3D TreeTransform(
        GlobeRender? globe,
        GlobeGeodesy.Frame? anchor,
        double east,
        double north,
        float height,
        Basis basis)
    {
        if (globe is null || anchor is not { } frame)
            return new Transform3D(basis, new Vector3((float)east, height, -(float)north));
        var surface = globe.SurfaceAt(east, north);
        var localAxes = new Basis(
            SimBridge.ToGodot(frame.ToLocalVector(surface.East)),
            SimBridge.ToGodot(frame.ToLocalVector(surface.Up)),
            SimBridge.ToGodot(frame.ToLocalVector(-surface.North)));
        return new Transform3D(localAxes * basis, GlobeRender.MeshPosition(frame, surface, height));
    }

    private void BeginUpload(ForestLayer layer, int buffer, double east, double north)
    {
        if (Globe is { } globe)
        {
            globe.Place(layer.Nodes[buffer], east, north, exactMesh: true);
            layer.Begin(buffer, Vector3.Zero);
        }
        else
            layer.Begin(buffer, new Vector3((float)east, 0, -(float)north));
    }

    private void StartRoadsideJob(bool synchronous = false)
    {
        if (!RoadsideEnabled)
        {
            return;
        }

        _roadsideDirty = false;
        _roadsideEast = _focusEast;
        _roadsideNorth = _focusNorth;
        _roadsideAgl = _agl;
        _lastRoadsideRevision = _structures?.RoadsideRevision ?? -1;

        _poplarNear0List.Clear();
        _poplarNear1List.Clear();
        _poplarMidList.Clear();
        _shadowPoplarList.Clear();
        ClearBocageRoadsideLists();

        double midRadius = _agl < 450.0 ? Math.Min(6000.0, _midRadius) : _midRadius;
        RoadsideJob job = _roadsideJobPool;
        job.Globe = Globe;
        job.Anchor = Globe?.UnitAt(_focusEast, _focusNorth).Basis;
        job.East = _focusEast;
        job.North = _focusNorth;
        job.Agl = _agl;
        job.MidBuildRadius = midRadius + 200.0;
        job.MidMinRadius = ForestLodModel.ComputeEffectiveMidMinRadius(in _lodRanges, _agl);
        job.NearRadius = ForestLodModel.ComputeEffectiveNearRadius(in _lodRanges, _agl);
        job.NearLod0Radius = _nearLod0Radius;
        job.ShadowsEnabled = _shadowsEnabled;
        job.Worker = null;
        job.Uploading = false;
        job.UploadLayer = 0;

        job.Blocks.Clear();
        if (_agl <= 2000.0 && _structures is { IsEnabled: true })
        {
            _structures.CopyRoadsideBlocks(job.Blocks);
            _structures.CopyRoadsideExclusions(job.Exclusions);
        }
        else
        {
            job.Exclusions.CopyFrom(0.0, EmptyCellExclusions, 0.0, EmptyBlockExclusions);
        }

        job.TileKeys.Clear();
        job.TileMap.Clear();
        if (_agl <= 2000.0)
        {
            double tileSearchRadius = job.MidBuildRadius + 32.0;
            int minTx = TileIndex(job.East - tileSearchRadius);
            int maxTx = TileIndex(job.East + tileSearchRadius);
            int minTy = TileIndex(job.North - tileSearchRadius);
            int maxTy = TileIndex(job.North + tileSearchRadius);
            lock (_tiles)
            {
                for (int ty = minTy; ty <= maxTy; ty++)
                {
                    for (int tx = minTx; tx <= maxTx; tx++)
                    {
                        int key = Key(tx, ty);
                        if (_tiles.TryGetValue(key, out ForestTile? tile))
                        {
                            job.TileKeys.Add(key);
                            job.TileMap.Add(key, tile);
                        }
                    }
                }
            }
        }

        _roadsideJob = job;

        if (synchronous)
        {
            BuildRoadsideInstances(job);
            job.Uploading = true;
            job.UploadLayer = 0;
        }
        else
        {
            job.Worker = Task.Run(() => BuildRoadsideInstances(job));
        }
    }

    private static readonly Dictionary<long, List<RoadsideExclusionIndex>> EmptyCellExclusions = new();
    private static readonly Dictionary<long, List<RoadsideBlockData>> EmptyBlockExclusions = new();

    private bool StepRoadside(long start)
    {
        RoadsideJob job = _roadsideJob!;
        if (job.Worker is { } worker)
        {
            if (!worker.IsCompleted)
            {
                return false;
            }

            try
            {
                worker.GetAwaiter().GetResult();
            }
            catch (Exception ex)
            {
                ReportError($"Roadside forest worker failed: {ex.GetBaseException().Message}");
                job.Worker = null;
                _roadsideJob = null;
                return true;
            }

            job.Worker = null;
            job.Uploading = true;
            job.UploadLayer = 0;
        }

        StepRoadsideUpload(job, start);
        return true;
    }

    private void BuildRoadsideInstances(RoadsideJob job)
    {
        if (job.Agl > 2000.0 || job.Blocks.Count == 0)
        {
            return;
        }

        double midMaxSq = job.MidBuildRadius * job.MidBuildRadius;
        double nearMaxSq = job.NearRadius * job.NearRadius;
        double lod0MaxSq = job.NearLod0Radius * job.NearLod0Radius;
        double midMinSq = job.MidMinRadius * job.MidMinRadius;

        for (int bIdx = 0; bIdx < job.Blocks.Count; bIdx++)
        {
            RoadsideBlockData block = job.Blocks[bIdx];
            RoadsideTreeCandidate[] candidates = block.Candidates;
            if (candidates.Length == 0)
            {
                continue;
            }

            double bMinE = block.BlockX * block.BlockSize;
            double bMinN = block.BlockY * block.BlockSize;
            double dxBox = Math.Max(0.0, Math.Max(bMinE - job.East, job.East - (bMinE + block.BlockSize)));
            double dnBox = Math.Max(0.0, Math.Max(bMinN - job.North, job.North - (bMinN + block.BlockSize)));
            if (dxBox * dxBox + dnBox * dnBox > midMaxSq)
            {
                continue;
            }

            for (int cIdx = 0; cIdx < candidates.Length; cIdx++)
            {
                RoadsideTreeCandidate c = candidates[cIdx];
                double dx = c.East - job.East;
                double dn = c.North - job.North;
                double distSq = dx * dx + dn * dn;
                if (distSq > midMaxSq)
                {
                    continue;
                }

                bool wantNear = distSq <= nearMaxSq;
                bool wantMid = distSq >= midMinSq;
                if ((!wantNear && !wantMid)
                    || Airfield.IsInClearZone(c.East, c.North, 40.0)
                    || _precincts?.Contains(c.East, c.North) == true
                    || job.Exclusions.IsBlocked(c.East, c.North)
                    || IsInResidentForest(job.TileMap, c.East, c.North))
                {
                    continue;
                }

                double ground = _map.HeightAt(c.East, c.North);
                if (IsWaterAt(c.East, c.North, ground))
                {
                    continue;
                }
                if (c.Kind != RoadsideAvenuePlanner.KindPoplar)
                {
                    AddBocageRoadsideCandidate(job, in c, distSq, lod0MaxSq, wantNear, wantMid, (float)ground);
                    continue;
                }

                var basis = Basis.Identity.Rotated(Vector3.Up, c.Yaw)
                    .Scaled(new Vector3(c.Scale, c.Scale, c.Scale));
                var instance = new Instance
                {
                    Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, (float)ground, basis),
                    Custom = new Color(
                        c.Phase,
                        1.0f,
                        ForestAssets.PoplarAtlasColumn / (float)SpeciesCount,
                        0.0f),
                };

                if (wantNear)
                {
                    if (distSq <= lod0MaxSq && _poplarNear0List.Count < MaxPoplarNear0)
                    {
                        _poplarNear0List.Add(instance);
                        if (job.ShadowsEnabled && _shadowPoplar is not null && _shadowPoplarList.Count < _shadowPoplar.Capacity)
                        {
                            var shadowBasis = Basis.Identity.Rotated(Vector3.Up, c.Yaw)
                                .Scaled(new Vector3(4.2f * c.Scale, 25.0f * c.Scale, 4.2f * c.Scale));
                            _shadowPoplarList.Add(new Instance
                            {
                                Transform = TreeTransform(job.Globe, job.Anchor, c.East, c.North, (float)ground, shadowBasis),
                            });
                        }
                    }

                    if (_poplarNear1List.Count < MaxPoplarNear1)
                    {
                        _poplarNear1List.Add(instance);
                    }
                }

                if (wantMid && _poplarMidList.Count < MaxPoplarMid)
                {
                    _poplarMidList.Add(instance);
                }
            }
        }
    }

    private void StepRoadsideUpload(RoadsideJob job, long start) =>
        StepRoadsideUploadAll(job, start);

    private static bool IsInResidentForest(Dictionary<int, ForestTile> tiles, double east, double north)
    {
        const double edgeClearance = 10.0;
        return IsForestCellCovered(tiles, east, north)
            || IsForestCellCovered(tiles, east + edgeClearance, north)
            || IsForestCellCovered(tiles, east - edgeClearance, north)
            || IsForestCellCovered(tiles, east, north + edgeClearance)
            || IsForestCellCovered(tiles, east, north - edgeClearance);
    }

    private static bool IsForestCellCovered(Dictionary<int, ForestTile> tiles, double east, double north)
    {
        int tx = TileIndex(east);
        int ty = TileIndex(north);
        if (!tiles.TryGetValue(Key(tx, ty), out ForestTile? tile) || tile.Coverage.Length == 0)
        {
            return false;
        }

        int cx = Math.Clamp((int)Math.Floor((east - tx * (double)TileMeters) / MidCell), 0, tile.MaskWidth - 1);
        int cy = Math.Clamp((int)Math.Floor((north - ty * (double)TileMeters) / MidCell), 0, tile.MaskHeight - 1);
        return tile.Covered(cy * tile.MaskWidth + cx);
    }

    private bool IsWaterAt(double east, double north, double ground)
    {
        if (_waterMask is not null)
        {
            WaterClass wc = _waterMask.ClassAt(east, north);
            if (wc == WaterClass.Water)
            {
                return true;
            }

            if (wc == WaterClass.Unknown && ground <= 0.5)
            {
                return true;
            }
        }
        else if (ground <= 0.5)
        {
            return true;
        }

        if (_waterways is not null && _waterways.Covers(east, north)
            && double.IsFinite(_waterways.SurfaceAt(east, north, 6.0, out _)))
        {
            return true;
        }

        return _carvedTerrain is not null && _carvedTerrain.IsNearRiver(east, north, 4.0);
    }

    private int SumNearInstances()
    {
        int total = 0;
        for (int species = 0; species < SpeciesCount; species++)
        {
            for (int lod = 0; lod < 2; lod++)
            {
                ForestLayer layer = _nearLayers[species, lod];
                if (layer.Active >= 0)
                {
                    total += layer.Buffers[layer.Active].VisibleInstanceCount;
                }
            }
        }

        if (_poplarNear0 is { Active: >= 0 })
        {
            total += _poplarNear0.Buffers[_poplarNear0.Active].VisibleInstanceCount;
        }

        if (_poplarNear1 is { Active: >= 0 })
        {
            total += _poplarNear1.Buffers[_poplarNear1.Active].VisibleInstanceCount;
        }
        return total + SumBocageNearInstances();
    }

    private int SumMidInstances()
    {
        int total = 0;
        for (int species = 0; species < SpeciesCount; species++)
        {
            ForestLayer layer = _midLayers[species];
            if (layer.Active >= 0)
            {
                total += layer.Buffers[layer.Active].VisibleInstanceCount;
            }
        }

        if (_poplarMid is { Active: >= 0 })
        {
            total += _poplarMid.Buffers[_poplarMid.Active].VisibleInstanceCount;
        }
        return total + SumBocageMidInstances();
    }

    private static int MidSpecies(ForestTile tile, int leaf, uint hash)
    {
        if ((uint)leaf < 3u && tile.LeafWeightTotals[leaf] > 0)
        {
            long target = (long)(hash % (ulong)tile.LeafWeightTotals[leaf]);
            for (int s = 0; s < SpeciesCount; s++)
            {
                target -= tile.LeafWeights[leaf, s];
                if (target < 0)
                {
                    return s;
                }
            }
        }

        // Fallback when a leaf class has no upland polygons in the tile.
        int roll = (int)(hash % 100u);
        return leaf switch
        {
            1 => roll < 45 ? 2 : roll < 80 ? 3 : 4,        // spruce, pine, fir
            2 => roll < 25 ? 0 : roll < 50 ? 1 : roll < 65 ? 5
                : roll < 82 ? 2 : roll < 94 ? 3 : 4,       // mixed
            _ => roll < 40 ? 1 : roll < 80 ? 0 : 5,        // oak, beech, birch
        };
    }

    private static uint Hash(int x, int y, int a, int b, int c, int salt)
    {
        uint hash = 2166136261u;
        hash = Mix(hash, (uint)x);
        hash = Mix(hash, (uint)y);
        hash = Mix(hash, (uint)a);
        hash = Mix(hash, (uint)b);
        hash = Mix(hash, (uint)c);
        hash = Mix(hash, (uint)salt);
        return hash;
    }

    private static uint Mix(uint hash, uint value)
    {
        hash ^= value;
        hash *= 16777619u;
        hash ^= hash >> 13;
        return hash;
    }

    private static float HashRange(int x, int y, int a, int b, int c, int salt) =>
        (Hash(x, y, a, b, c, salt) & 0xFFFFFF) / 16777216.0f;

    private double DistanceSquared(double east, double north,
        double otherEast, double otherNorth)
    {
        double de = east - otherEast;
        double dn = north - otherNorth;
        return de * de + dn * dn;
    }

    private static bool Exceeded(long start) =>
        (Stopwatch.GetTimestamp() - start) * 1000.0 / Stopwatch.Frequency
        >= _frameBudgetMs;

    private static int TileIndex(double value) =>
        (int)Math.Floor(value / TileMeters);

    private static int Key(int x, int y) => y * 100_000 + x;

    private void ReportError(string message)
    {
        if (message != _lastError)
        {
            _lastError = message;
            GD.PushWarning(message);
        }
    }

    private readonly HashSet<int> _requiredSet = new();
    private readonly HashSet<int> _keepSet = new();
    private readonly List<int> _staleList = new();
    private readonly List<int> _completed = new();
}
