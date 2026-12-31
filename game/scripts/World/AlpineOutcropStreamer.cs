using System;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Camera-centered, zero-allocation GPU-instanced 3D faceted alpine cliff buttress, ridge crag,
/// stratified calcareous ledge, talus boulder &amp; moorland crag streamer (ADR-0070 / Spec 0167).
/// Mirrors <see cref="GroundClutterRing"/>'s incremental cached-cell + <see cref="IThreadPoolWorkItem"/>
/// architecture with flat-lowland fast skip (<c>0.00 ms</c> over London/Normandy), Early-Z opaque
/// <c>cull_back</c> rendering at <see cref="WorldDrawOrder.AlpineOutcrop"/>, smooth vertex-stage
/// shrink fading (zero <c>discard</c>), cached-RID <see cref="RenderingServer.MultimeshSetBuffer"/>
/// uploads, flat &amp; <c>--globe</c> tangent frames, and strict airfield/road/precinct/water exclusion.
/// </summary>
public sealed partial class AlpineOutcropStreamer : Node3D
{
    private const int Stride = 16; // Transform3D (12) + CustomData (4)
    private const int MaxButtresses = 2800;
    private const int MaxRidgeTeeth = 900;
    private const int MaxStratifiedLedges = 800;
    private const int MaxBoulders = 4000;
    private const int MaxMoorCrags = 500;
    private const int MaxNearShadows = AlpineOutcropModel.MaxNearShadowInstances;
    private const int CandidatesPerCell = 8;
    private const double StencilStepMeters = 28.0;

    private static readonly int[] LayerCapacities =
    {
        MaxButtresses,
        MaxRidgeTeeth,
        MaxStratifiedLedges,
        MaxBoulders,
        MaxMoorCrags,
    };

    private static readonly string[] LayerNames =
    {
        "AlpineCliffButtresses",
        "AlpineRidgeTeeth",
        "AlpineStratifiedLedges",
        "AlpineTalusBoulders",
        "AlpineMoorCrags",
    };

    private static readonly Aabb SharedRingAabb = new(
        new Vector3(-2800.0f, -1500.0f, -2800.0f),
        new Vector3(5600.0f, 8000.0f, 5600.0f));

    private static readonly Aabb NearShadowAabb = new(
        new Vector3(-1350.0f, -1200.0f, -1350.0f),
        new Vector3(2700.0f, 7500.0f, 2700.0f));

    private static readonly StringName ParamAglFade = "agl_fade";
    private static readonly StringName ParamFadeStart = "fade_start";
    private static readonly StringName ParamFadeEnd = "fade_end";
    private static readonly StringName ParamNightGain = "night_gain";
    private static readonly StringName ParamUseLithologyCustom = "use_lithology_custom";
    private static readonly StringName ParamOutcropFrameBasis = "outcrop_frame_basis";
    private static readonly StringName ParamRockCliffDetailArr = "rock_cliff_detail_arr";
    private static readonly StringName ParamRockCliffNormalArr = "rock_cliff_normal_arr";
    private static readonly StringName ParamRockAtlasEnabled = "rock_atlas_enabled";

    private sealed class OutcropBuildJob(AlpineOutcropStreamer owner) : IThreadPoolWorkItem
    {
        public int CenterGx;
        public int CenterGy;
        public double FocusE;
        public double FocusN;
        public int CacheRevision;
        public int WriteBufferIdx;
        public AlpineOutcropQualityBudget Budget;
        public AirfieldSpatialIndex AirfieldIndex = null!;

        public void Execute() => owner.ExecuteBuildJob(this);
    }

    private struct GeoLinearizer
    {
        public double RefE;
        public double RefN;
        public double Lon0;
        public double Lat0;
        public double DLonDE;
        public double DLonDN;
        public double DLatDE;
        public double DLatDN;

        public readonly (double LonDeg, double LatDeg) Resolve(double east, double north)
        {
            double de = east - RefE;
            double dn = north - RefN;
            return (Lon0 + de * DLonDE + dn * DLonDN, Lat0 + de * DLatDE + dn * DLatDN);
        }
    }

    private ITerrainSource _map = null!;
    private GlobeRender? _globe;
    private WaterMask? _waterMask;
    private WaterwayData? _waterways;
    private CarvedTerrain? _carvedTerrain;
    private StructureStreamer? _structures;
    private ForestStreamer? _forests;
    private MountainLithologyCatalog? _lithology;
    private int _dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear;

    private readonly MultiMesh?[] _multiMeshes = new MultiMesh?[AlpineOutcropModel.ArchetypeCount];
    private readonly MultiMeshInstance3D?[] _nodes = new MultiMeshInstance3D?[AlpineOutcropModel.ArchetypeCount];
    private readonly Rid[] _mmRids = new Rid[AlpineOutcropModel.ArchetypeCount];
    private readonly ShaderMaterial?[] _materials = new ShaderMaterial?[AlpineOutcropModel.ArchetypeCount];
    private readonly ArrayMesh?[] _meshes = new ArrayMesh?[AlpineOutcropModel.ArchetypeCount];
    private readonly int[] _visibleCounts = new int[AlpineOutcropModel.ArchetypeCount];
    private readonly float[][][] _buffers = new float[AlpineOutcropModel.ArchetypeCount][][];

    private MultiMesh? _nearShadowMultiMesh;
    private MultiMeshInstance3D? _nearShadowNode;
    private Rid _nearShadowRid;
    private ShaderMaterial? _nearShadowMaterial;
    private int _nearShadowVisibleCount;
    private readonly float[][] _nearShadowBuffers = [new float[MaxNearShadows * Stride], new float[MaxNearShadows * Stride]];

    private readonly AlpineOutcropCellCache _cellCache = new();
    private readonly StructureStreamer.RoadsideExclusionSnapshot _roadsideSnapshot = new();
    private OutcropBuildJob _buildJob = null!;

    private int _frontBufferIdx;
    private int _workerBusy;
    private int _completedReady;
    private int _completedBufferIdx;
    private readonly int[] _completedCounts = new int[AlpineOutcropModel.ArchetypeCount];
    private int _completedShadowCount;
    private double _completedFocusE;
    private double _completedFocusN;
    private bool _disposed;

    private bool _featureEnabled;
    private AlpineOutcropQualityBudget _budget = AlpineOutcropModel.BudgetForQuality(GraphicsQualityPreset.High);
    private bool _hasCell;
    private int _lastCellX;
    private int _lastCellY;
    private bool _hasPendingRequest;
    private int _desiredGx;
    private int _desiredGy;
    private double _desiredFocusE;
    private double _desiredFocusN;
    private int _cacheRevision = 1;
    private int _lastStructureRoadsideRev = -1;
    private int _snapshotRoadsideRev = -1;
    private AirfieldSpatialIndex? _lastAirfieldIndex;

    private float _lastAglFade = -1.0f;
    private float _lastNightGain = float.NaN;
    private int _totalVisibleInstances;

    public bool Enabled => _featureEnabled && _budget.Enabled;
    public int TotalVisibleInstances => _totalVisibleInstances;

    internal void Build(
        ITerrainSource map,
        WaterMask? waterMask,
        WaterwayData? waterways,
        CarvedTerrain? carvedTerrain,
        StructureStreamer? structures,
        ForestStreamer? forests,
        GlobeRender? globe,
        GraphicsQualityPreset quality,
        bool enabled = true,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear)
    {
        _map = map;
        _waterMask = waterMask;
        _waterways = waterways;
        _carvedTerrain = carvedTerrain;
        _structures = structures;
        _forests = forests;
        _globe = globe;
        _dayOfYear = dayOfYear;
        _lithology = TerrainWorld.GetSharedMountainLithology();
        _buildJob = new OutcropBuildJob(this);
        _budget = AlpineOutcropModel.BudgetForQuality(quality);
        _featureEnabled = enabled && DisplayServer.GetName() != "headless";
        if (!_featureEnabled)
        {
            Visible = false;
            SetProcess(false);
            return;
        }

        var rockShader = GD.Load<Shader>("res://assets/shaders/ground_clutter_rock.gdshader");
        if (rockShader is null)
        {
            _featureEnabled = false;
            Visible = false;
            SetProcess(false);
            return;
        }

        bool hasRockAtlas = TerrainWorld.TryGetRockCliffAtlas(out Texture2DArray? detailArr, out Texture2DArray? normalArr);
        for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
        {
            int cap = LayerCapacities[a];
            _buffers[a] = [new float[cap * Stride], new float[cap * Stride]];

            var mat = new ShaderMaterial { Shader = rockShader };
            mat.SetShaderParameter(ParamUseLithologyCustom, 1.0f);
            mat.SetShaderParameter(ParamAglFade, 1.0f);
            mat.SetShaderParameter(ParamNightGain, 1.0f);
            if (hasRockAtlas)
            {
                mat.SetShaderParameter(ParamRockCliffDetailArr, detailArr!);
                mat.SetShaderParameter(ParamRockCliffNormalArr, normalArr!);
                mat.SetShaderParameter(ParamRockAtlasEnabled, 1.0f);
            }
            WorldDrawOrder.Set(mat, WorldDrawOrder.AlpineOutcrop);
            _materials[a] = mat;

            ArrayMesh mesh = AlpineOutcropMeshes.BuildArchetypeMesh((AlpineOutcropArchetype)a, mat);
            _meshes[a] = mesh;

            var mm = new MultiMesh
            {
                TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
                UseColors = false,
                UseCustomData = true,
                Mesh = mesh,
                InstanceCount = cap,
                VisibleInstanceCount = 0,
                CustomAabb = SharedRingAabb,
            };
            _multiMeshes[a] = mm;
            _mmRids[a] = mm.GetRid();

            var node = new MultiMeshInstance3D
            {
                Name = LayerNames[a],
                Multimesh = mm,
                CustomAabb = SharedRingAabb,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                GIMode = GeometryInstance3D.GIModeEnum.Disabled,
                Visible = false,
            };
            _nodes[a] = node;
            AddChild(node);
        }

        // Ultra-only near-buttress/crag shadow caster (< 1.2 km) keeping distant shadow cost at 0.
        _nearShadowMaterial = new ShaderMaterial { Shader = rockShader };
        _nearShadowMaterial.SetShaderParameter(ParamUseLithologyCustom, 1.0f);
        _nearShadowMaterial.SetShaderParameter(ParamFadeStart, 950.0f);
        _nearShadowMaterial.SetShaderParameter(ParamFadeEnd, 1200.0f);
        _nearShadowMaterial.SetShaderParameter(ParamAglFade, 1.0f);
        _nearShadowMaterial.SetShaderParameter(ParamNightGain, 1.0f);

        _nearShadowMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = false,
            UseCustomData = true,
            Mesh = _meshes[(int)AlpineOutcropArchetype.CliffButtress],
            InstanceCount = MaxNearShadows,
            VisibleInstanceCount = 0,
            CustomAabb = NearShadowAabb,
        };
        _nearShadowRid = _nearShadowMultiMesh.GetRid();
        _nearShadowNode = new MultiMeshInstance3D
        {
            Name = "AlpineNearShadowButtresses",
            Multimesh = _nearShadowMultiMesh,
            MaterialOverride = _nearShadowMaterial,
            CustomAabb = NearShadowAabb,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.ShadowsOnly,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            Visible = false,
        };
        AddChild(_nearShadowNode);

        ApplyBudgetUniforms();
        Visible = false;
        SetProcess(false);
    }

    public void SetQualityPreset(GraphicsQualityPreset preset)
    {
        AlpineOutcropQualityBudget next = AlpineOutcropModel.BudgetForQuality(preset);
        if (next == _budget)
        {
            return;
        }

        _budget = next;
        if (!_featureEnabled)
        {
            return;
        }

        ApplyBudgetUniforms();
        if (!_budget.Enabled)
        {
            HideAllNodes();
            SetProcess(false);
            return;
        }

        if (_hasCell)
        {
            CommitCompletedWorkerBuild();
            _hasPendingRequest = true;
            TryDispatchBuildWorker();
            SetProcess(true);
        }
    }

    public void SetLighting(float sunElevationDeg)
    {
        if (!_featureEnabled)
        {
            return;
        }

        float t = Math.Clamp((sunElevationDeg + 6.0f) / 14.0f, 0.0f, 1.0f);
        float nightGain = 0.06f + 0.94f * (t * t * (3.0f - 2.0f * t));
        if (MathF.Abs(nightGain - _lastNightGain) < 1e-3f)
        {
            return;
        }

        _lastNightGain = nightGain;
        for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
        {
            _materials[a]?.SetShaderParameter(ParamNightGain, nightGain);
        }
    }

    public void UpdateFocus(double east, double north, double altitudeMslM)
    {
        if (!Enabled)
        {
            return;
        }

        CommitCompletedWorkerBuild();

        double ground = _map.HeightAt(east, north);
        double agl = Math.Max(0.0, altitudeMslM - ground);
        float fade = (float)AlpineOutcropModel.ComputeAglFade(agl);
        if (fade <= 0.005f)
        {
            if (Visible) { HideAllNodes(); SetProcess(false); }
            _lastAglFade = 0.0f;
            return;
        }
        if (!Visible && _totalVisibleInstances > 0) RestoreVisibleNodes();
        if (MathF.Abs(fade - _lastAglFade) > 0.01f)
        {
            _lastAglFade = fade;
            for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++) _materials[a]?.SetShaderParameter(ParamAglFade, fade);
            _nearShadowMaterial?.SetShaderParameter(ParamAglFade, fade);
        }

        int roadsideRev = _structures is { IsEnabled: true } ? _structures.RoadsideRevision : 0;
        AirfieldSpatialIndex currentAfIndex = Airfield.RegisteredSpatialIndex;
        bool inputsChanged = false;
        if (roadsideRev != _lastStructureRoadsideRev || !ReferenceEquals(currentAfIndex, _lastAirfieldIndex))
        {
            _lastStructureRoadsideRev = roadsideRev;
            _lastAirfieldIndex = currentAfIndex;
            _cacheRevision++;
            inputsChanged = true;
        }

        int gx = AlpineOutcropModel.CellIndex(east);
        int gy = AlpineOutcropModel.CellIndex(north);
        if (_hasCell && gx == _lastCellX && gy == _lastCellY && !inputsChanged)
        {
            if (_hasPendingRequest && Volatile.Read(ref _workerBusy) == 0)
            {
                TryDispatchBuildWorker();
            }

            return;
        }

        _hasCell = true;
        _lastCellX = gx;
        _lastCellY = gy;
        _desiredGx = gx;
        _desiredGy = gy;
        _desiredFocusE = east;
        _desiredFocusN = north;
        _hasPendingRequest = true;
        SetProcess(true);
        TryDispatchBuildWorker();
    }

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("outcrops");
        if (Volatile.Read(ref _disposed))
        {
            return;
        }

        CommitCompletedWorkerBuild();
        if (_hasPendingRequest && Volatile.Read(ref _workerBusy) == 0)
        {
            TryDispatchBuildWorker();
        }
        else if (Volatile.Read(ref _workerBusy) == 0 && Volatile.Read(ref _completedReady) == 0)
        {
            // Idle between cell crossings: zero per-frame _Process overhead.
            SetProcess(false);
        }
    }

    public override void _ExitTree()
    {
        DisposeResources();
    }

    internal void DisposeResources()
    {
        if (Volatile.Read(ref _disposed))
        {
            return;
        }

        Volatile.Write(ref _disposed, true);
        SetProcess(false);
        var spin = new SpinWait();
        while (Volatile.Read(ref _workerBusy) != 0)
        {
            spin.SpinOnce();
        }

        for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
        {
            if (_nodes[a] is { } n && GodotObject.IsInstanceValid(n))
            {
                n.Multimesh = null;
                n.MaterialOverride = null;
            }

            _multiMeshes[a]?.Dispose();
            _multiMeshes[a] = null;
            _meshes[a]?.Dispose();
            _meshes[a] = null;
            _materials[a]?.Dispose();
            _materials[a] = null;
        }

        if (_nearShadowNode is { } sn && GodotObject.IsInstanceValid(sn))
        {
            sn.Multimesh = null;
            sn.MaterialOverride = null;
        }

        _nearShadowMultiMesh?.Dispose();
        _nearShadowMultiMesh = null;
        _nearShadowMaterial?.Dispose();
        _nearShadowMaterial = null;
    }

    private void ApplyBudgetUniforms()
    {
        SetFadePair(AlpineOutcropArchetype.CliffButtress, _budget.ButtressFadeStartM, _budget.ButtressFadeEndM);
        SetFadePair(AlpineOutcropArchetype.StratifiedLedge, _budget.ButtressFadeStartM, _budget.ButtressFadeEndM);
        SetFadePair(AlpineOutcropArchetype.RidgeTooth, _budget.ButtressFadeStartM, _budget.ButtressFadeEndM);
        SetFadePair(AlpineOutcropArchetype.MoorCrag, _budget.CragFadeStartM, _budget.CragFadeEndM);
        SetFadePair(AlpineOutcropArchetype.TalusBoulder, _budget.BoulderFadeStartM, _budget.BoulderFadeEndM);
    }

    private void SetFadePair(AlpineOutcropArchetype archetype, double startM, double endM)
    {
        ShaderMaterial? mat = _materials[(int)archetype];
        if (mat is null)
        {
            return;
        }

        mat.SetShaderParameter(ParamFadeStart, (float)startM);
        mat.SetShaderParameter(ParamFadeEnd, (float)endM);
    }

    private void HideAllNodes()
    {
        Visible = false;
        for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
            if (_nodes[a] is { Visible: true } n) n.Visible = false;
        if (_nearShadowNode is { Visible: true }) _nearShadowNode.Visible = false;
    }

    private void RestoreVisibleNodes()
    {
        Visible = true;
        for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
            if (_nodes[a] is { } n) n.Visible = _visibleCounts[a] > 0;
        if (_nearShadowNode is not null)
            _nearShadowNode.Visible = _budget.CastNearButtressShadows && _nearShadowVisibleCount > 0;
    }

    private void TryDispatchBuildWorker()
    {
        if (!_hasPendingRequest || !_budget.Enabled || Volatile.Read(ref _disposed) || Volatile.Read(ref _completedReady) != 0)
            return;
        if (Interlocked.CompareExchange(ref _workerBusy, 1, 0) != 0)
            return;

        _hasPendingRequest = false;
        if (_structures is { IsEnabled: true } structures && _snapshotRoadsideRev != structures.RoadsideRevision)
        {
            structures.CopyRoadsideExclusions(_roadsideSnapshot);
            _snapshotRoadsideRev = structures.RoadsideRevision;
        }

        _buildJob.CenterGx = _desiredGx;
        _buildJob.CenterGy = _desiredGy;
        _buildJob.FocusE = _desiredFocusE;
        _buildJob.FocusN = _desiredFocusN;
        _buildJob.CacheRevision = _cacheRevision;
        _buildJob.WriteBufferIdx = 1 - _frontBufferIdx;
        _buildJob.Budget = _budget;
        _buildJob.AirfieldIndex = _lastAirfieldIndex ?? Airfield.RegisteredSpatialIndex;
        ThreadPool.UnsafeQueueUserWorkItem(_buildJob, preferLocal: false);
    }

    private bool CommitCompletedWorkerBuild()
    {
        if (Interlocked.Exchange(ref _completedReady, 0) == 0)
        {
            return false;
        }

        if (Volatile.Read(ref _disposed) || !_budget.Enabled)
        {
            return false;
        }

        int bufIdx = _completedBufferIdx;
        double focusE = _completedFocusE;
        double focusN = _completedFocusN;
        _frontBufferIdx = bufIdx;

        int total = 0;
        var flatOrigin = new Vector3((float)focusE, 0.0f, -(float)focusN);

        for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
        {
            MultiMeshInstance3D? node = _nodes[a];
            if (node is null)
            {
                continue;
            }

            int count = _completedCounts[a];
            total += count;

            if (count > 0)
            {
                if (_globe is { } globe)
                {
                    globe.Place(node, focusE, focusN, exactMesh: true);
                    _materials[a]?.SetShaderParameter(ParamOutcropFrameBasis, node.GlobalBasis);
                }
                else
                {
                    node.Position = flatOrigin;
                }

                RenderingServer.MultimeshSetBuffer(_mmRids[a], _buffers[a][bufIdx]);
                if (count != _visibleCounts[a])
                {
                    RenderingServer.MultimeshSetVisibleInstances(_mmRids[a], count);
                    _visibleCounts[a] = count;
                }

                if (!node.Visible)
                {
                    node.Visible = true;
                }
            }
            else
            {
                if (_visibleCounts[a] != 0)
                {
                    RenderingServer.MultimeshSetVisibleInstances(_mmRids[a], 0);
                    _visibleCounts[a] = 0;
                }

                if (node.Visible)
                {
                    node.Visible = false;
                }
            }
        }

        if (_nearShadowNode is not null)
        {
            int sc = _budget.CastNearButtressShadows ? _completedShadowCount : 0;
            if (sc > 0)
            {
                if (_globe is { } globe)
                {
                    globe.Place(_nearShadowNode, focusE, focusN, exactMesh: true);
                }
                else
                {
                    _nearShadowNode.Position = flatOrigin;
                }

                RenderingServer.MultimeshSetBuffer(_nearShadowRid, _nearShadowBuffers[bufIdx]);
                if (sc != _nearShadowVisibleCount)
                {
                    RenderingServer.MultimeshSetVisibleInstances(_nearShadowRid, sc);
                    _nearShadowVisibleCount = sc;
                }

                if (!_nearShadowNode.Visible)
                {
                    _nearShadowNode.Visible = true;
                }
            }
            else
            {
                if (_nearShadowVisibleCount != 0)
                {
                    RenderingServer.MultimeshSetVisibleInstances(_nearShadowRid, 0);
                    _nearShadowVisibleCount = 0;
                }

                if (_nearShadowNode.Visible)
                {
                    _nearShadowNode.Visible = false;
                }
            }
        }

        _totalVisibleInstances = total;
        bool shouldBeVisible = total > 0 && _lastAglFade > 0.005f;
        if (Visible != shouldBeVisible)
        {
            Visible = shouldBeVisible;
        }

        return true;
    }

    private void ExecuteBuildJob(OutcropBuildJob job)
    {
        try
        {
            if (Volatile.Read(ref _disposed))
            {
                return;
            }

            Span<int> counts = stackalloc int[AlpineOutcropModel.ArchetypeCount];
            counts.Clear();
            int shadowCount = BuildRingIntoBuffers(job, counts);

            if (!Volatile.Read(ref _disposed))
            {
                _completedBufferIdx = job.WriteBufferIdx;
                for (int a = 0; a < AlpineOutcropModel.ArchetypeCount; a++)
                {
                    _completedCounts[a] = counts[a];
                }

                _completedShadowCount = shadowCount;
                _completedFocusE = job.FocusE;
                _completedFocusN = job.FocusN;
                Volatile.Write(ref _completedReady, 1);
            }
        }
        catch (Exception error)
        {
            GD.PushWarning($"[alpine-outcrops] async build failed: {error.Message}");
        }
        finally
        {
            Volatile.Write(ref _workerBusy, 0);
        }
    }

    private int BuildRingIntoBuffers(OutcropBuildJob job, Span<int> counts)
    {
        GlobeGeodesy.Frame? anchor = _globe?.UnitAt(job.FocusE, job.FocusN).Basis;
        GeoLinearizer geo = BuildGeoLinearizer(job.FocusE, job.FocusN);
        bool hasRoadside = _structures is { IsEnabled: true };
        AlpineOutcropQualityBudget budget = job.Budget;

        Span<int> caps = stackalloc int[AlpineOutcropModel.ArchetypeCount];
        caps[(int)AlpineOutcropArchetype.CliffButtress] = Math.Min(budget.MaxButtresses, MaxButtresses);
        caps[(int)AlpineOutcropArchetype.RidgeTooth] = Math.Min(budget.MaxRidgeTeeth, MaxRidgeTeeth);
        caps[(int)AlpineOutcropArchetype.StratifiedLedge] = Math.Min(budget.MaxStratifiedLedges, MaxStratifiedLedges);
        caps[(int)AlpineOutcropArchetype.TalusBoulder] = Math.Min(budget.MaxBoulders, MaxBoulders);
        caps[(int)AlpineOutcropArchetype.MoorCrag] = Math.Min(budget.MaxMoorCrags, MaxMoorCrags);

        Span<double> maxDistSq = stackalloc double[AlpineOutcropModel.ArchetypeCount];
        double buttressMax = budget.ButtressFadeEndM + 120.0;
        double cragMax = budget.CragFadeEndM + 120.0;
        double boulderMax = budget.BoulderFadeEndM + 100.0;
        maxDistSq[(int)AlpineOutcropArchetype.CliffButtress] = buttressMax * buttressMax;
        maxDistSq[(int)AlpineOutcropArchetype.StratifiedLedge] = buttressMax * buttressMax;
        maxDistSq[(int)AlpineOutcropArchetype.RidgeTooth] = buttressMax * buttressMax;
        maxDistSq[(int)AlpineOutcropArchetype.MoorCrag] = cragMax * cragMax;
        maxDistSq[(int)AlpineOutcropArchetype.TalusBoulder] = boulderMax * boulderMax;

        double ringMaxDist = Math.Min(AlpineOutcropModel.MaxRingRadiusMeters, buttressMax);
        int maxRingCells = Math.Min(
            AlpineOutcropModel.GridRadiusCells,
            (int)Math.Ceiling(ringMaxDist / AlpineOutcropModel.CellSizeMeters) + 1);
        double outerCellDistSq = (ringMaxDist + AlpineOutcropModel.CellSizeMeters) * (ringMaxDist + AlpineOutcropModel.CellSizeMeters);
        const double nearShadowSq = AlpineOutcropModel.MaxNearShadowRadiusMeters * AlpineOutcropModel.MaxNearShadowRadiusMeters;
        float[] shadowBuf = _nearShadowBuffers[job.WriteBufferIdx];
        int shadowCount = 0;

        // Concentric square shells outward from camera so closest silhouettes claim budget first.
        for (int shell = 0; shell <= maxRingCells; shell++)
        {
            if (shell == 0)
            {
                ProcessCell(
                    job.CenterGx, job.CenterGy, job, in geo, anchor, hasRoadside,
                    outerCellDistSq, caps, maxDistSq, counts, shadowBuf, nearShadowSq, ref shadowCount);
                continue;
            }

            for (int dx = -shell; dx <= shell; dx++)
            {
                ProcessCell(
                    job.CenterGx + dx, job.CenterGy - shell, job, in geo, anchor, hasRoadside,
                    outerCellDistSq, caps, maxDistSq, counts, shadowBuf, nearShadowSq, ref shadowCount);
                ProcessCell(
                    job.CenterGx + dx, job.CenterGy + shell, job, in geo, anchor, hasRoadside,
                    outerCellDistSq, caps, maxDistSq, counts, shadowBuf, nearShadowSq, ref shadowCount);
            }

            for (int dy = -shell + 1; dy <= shell - 1; dy++)
            {
                ProcessCell(
                    job.CenterGx - shell, job.CenterGy + dy, job, in geo, anchor, hasRoadside,
                    outerCellDistSq, caps, maxDistSq, counts, shadowBuf, nearShadowSq, ref shadowCount);
                ProcessCell(
                    job.CenterGx + shell, job.CenterGy + dy, job, in geo, anchor, hasRoadside,
                    outerCellDistSq, caps, maxDistSq, counts, shadowBuf, nearShadowSq, ref shadowCount);
            }
        }

        return shadowCount;
    }

    private void ProcessCell(
        int gx,
        int gy,
        OutcropBuildJob job,
        in GeoLinearizer geo,
        GlobeGeodesy.Frame? anchor,
        bool hasRoadside,
        double outerCellDistSq,
        ReadOnlySpan<int> caps,
        ReadOnlySpan<double> maxDistSq,
        Span<int> counts,
        float[] shadowBuf,
        double nearShadowSq,
        ref int shadowCount)
    {
        const double grid = AlpineOutcropModel.CellSizeMeters;
        double cellCenterE = gx * grid + grid * 0.5;
        double cellCenterN = gy * grid + grid * 0.5;
        double deCenter = cellCenterE - job.FocusE;
        double dnCenter = cellCenterN - job.FocusN;
        if (deCenter * deCenter + dnCenter * dnCenter > outerCellDistSq)
        {
            return;
        }

        if (!_cellCache.TryGetCell(gx, gy, job.CacheRevision, out int slot))
        {
            PopulateCellSlice(slot, gx, gy, job.CacheRevision, cellCenterE, cellCenterN, in geo, job.AirfieldIndex, hasRoadside);
        }

        ref readonly CachedAlpineOutcropCell cell = ref _cellCache.GetCellRef(slot);
        if (cell.IsEmpty || cell.ItemCount <= 0)
        {
            return;
        }

        ReadOnlySpan<CachedAlpineOutcropItem> items = _cellCache.GetActiveItems(slot);
        bool isGlobe = anchor.HasValue;
        Vector3 cellOriginInAnchor = Vector3.Zero;
        Vector3 cellAxisEast = Vector3.Right;
        Vector3 cellAxisUp = Vector3.Up;
        Vector3 cellAxisNegNorth = Vector3.Back;
        Basis cellAxes = Basis.Identity;
        float flatCellOffsetE = (float)(cell.CellCenterE - job.FocusE);
        float flatCellOffsetN = (float)(cell.CellCenterN - job.FocusN);

        if (anchor is { } frame)
        {
            cellOriginInAnchor = SimBridge.ToGodot(frame.ToLocalVector(cell.GlobeSurfaceOrigin - frame.Origin));
            cellAxisEast = SimBridge.ToGodot(frame.ToLocalVector(cell.GlobeEast));
            cellAxisUp = SimBridge.ToGodot(frame.ToLocalVector(cell.GlobeUp));
            cellAxisNegNorth = SimBridge.ToGodot(frame.ToLocalVector(-cell.GlobeNorth));
            cellAxes = new Basis(cellAxisEast, cellAxisUp, cellAxisNegNorth);
        }

        for (int i = 0; i < items.Length; i++)
        {
            ref readonly CachedAlpineOutcropItem item = ref items[i];
            int archIdx = (int)item.Archetype;
            if (counts[archIdx] >= caps[archIdx])
            {
                continue;
            }

            double de = deCenter + item.OffsetEastM;
            double dn = dnCenter + item.OffsetNorthM;
            double distSq = de * de + dn * dn;
            if (distSq > maxDistSq[archIdx])
            {
                continue;
            }

            Basis localBasis = BuildOutcropLocalBasis(in item);
            float localE = item.OffsetEastM - item.OutwardE * item.EmbedInwardM;
            float localN = item.OffsetNorthM - item.OutwardN * item.EmbedInwardM;
            float localY = item.GroundY - item.EmbedDownM;

            Transform3D tf = isGlobe
                ? new Transform3D(
                    cellAxes * localBasis,
                    cellOriginInAnchor
                        + cellAxisEast * localE
                        - cellAxisNegNorth * localN
                        + cellAxisUp * localY)
                : new Transform3D(
                    localBasis,
                    new Vector3(flatCellOffsetE + localE, localY, -(flatCellOffsetN + localN)));

            float[] buf = _buffers[archIdx][job.WriteBufferIdx];
            Vector3 tnLocal = new(item.NormalE, item.NormalU, -item.NormalN);
            if (isGlobe)
            {
                tnLocal = (cellAxes * tnLocal).Normalized();
            }

            float packedA = AlpineOutcropModel.PackCustomA(tnLocal.X, tnLocal.Z, item.RockLayer, item.HasStrata != 0, item.Seed01);
            WriteInstance(buf, counts[archIdx], in tf, item.AlbedoR, item.AlbedoG, item.AlbedoB, packedA);
            counts[archIdx]++;

            if (job.Budget.CastNearButtressShadows
                && shadowCount < MaxNearShadows
                && distSq <= nearShadowSq
                && (item.Archetype == AlpineOutcropArchetype.CliffButtress
                    || item.Archetype == AlpineOutcropArchetype.RidgeTooth
                    || item.Archetype == AlpineOutcropArchetype.StratifiedLedge))
            {
                WriteInstance(shadowBuf, shadowCount, in tf, item.AlbedoR, item.AlbedoG, item.AlbedoB, packedA);
                shadowCount++;
            }
        }
    }

    private void PopulateCellSlice(
        int slot,
        int gx,
        int gy,
        int cacheRev,
        double cellCenterE,
        double cellCenterN,
        in GeoLinearizer geo,
        AirfieldSpatialIndex afIndex,
        bool hasRoadside)
    {
        const double grid = AlpineOutcropModel.CellSizeMeters;
        double baseE = gx * grid;
        double baseN = gy * grid;

        (double lonDeg, double latDeg) = geo.Resolve(cellCenterE, cellCenterN);
        AlpineTreelineProfile treeline = AlpineTreelineModel.ResolveProfile(lonDeg, latDeg);
        ref readonly AlpineLithologyPalette palette = ref AlpineOutcropModel.GetPalette(treeline.Range);
        bool hasLith = _lithology is not null;
        MountainLithologyCatalog.LithologyProfile lith = hasLith
            ? _lithology!.SampleAtLocal(cellCenterE, cellCenterN)
            : MountainLithologyCatalog.FallbackAlpineProfile;
        double snowLineM = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(_dayOfYear, latDeg);

        // Ultra-fast flat-lowland skip (5 coarse samples): 0 instances & near-zero CPU over London/Normandy.
        double h00 = _map.HeightAt(baseE, baseN);
        double h10 = _map.HeightAt(baseE + grid, baseN);
        double h01 = _map.HeightAt(baseE, baseN + grid);
        double h11 = _map.HeightAt(baseE + grid, baseN + grid);
        double hMid = _map.HeightAt(cellCenterE, cellCenterN);

        if (!AlpineOutcropModel.CanCellContainOutcrops(in palette, h00, h10, h01, h11, hMid))
        {
            _cellCache.CommitCell(slot, gx, gy, cacheRev, isEmpty: true, cellCenterE, cellCenterN, 0);
            return;
        }

        double cellSlopeA = GroundClutterCellCache.EstimateCellSlopeSin(h00, h10, h01, h11, grid);
        double cellSlopeB = AlpineTreelineModel.ComputeSinSlopeFrom3Tap(hMid, _map.HeightAt(cellCenterE + 36.0, cellCenterN), _map.HeightAt(cellCenterE, cellCenterN + 36.0), 36.0);
        double cellMaxSlopeSin = Math.Max(cellSlopeA, cellSlopeB);

        LandmarkPrecincts? precincts = _structures?.Precincts;
        Span<CachedAlpineOutcropItem> dest = _cellCache.GetItemsSpan(slot);
        int written = 0;

        for (int k = 0; k < CandidatesPerCell && written < AlpineOutcropCellCache.MaxItemsPerCell; k++)
        {
            uint itemHash = AlpineOutcropModel.HashCell(gx, gy, (uint)(k * 61 + 19));
            double u = (itemHash & 0xFFFu) / 4096.0;
            double v = ((itemHash >> 12) & 0xFFFu) / 4096.0;
            double east = baseE + u * grid;
            double north = baseN + v * grid;

            if (afIndex.IsInAnyClearZone(east, north, 60.0)
                || (hasRoadside && _roadsideSnapshot.IsBlocked(east, north))
                || (precincts is not null && precincts.Contains(east, north)))
            {
                continue;
            }

            double hC = _map.HeightAt(east, north);
            if (IsWaterAt(east, north, hC))
            {
                continue;
            }

            double hE = _map.HeightAt(east + StencilStepMeters, north);
            double hW = _map.HeightAt(east - StencilStepMeters, north);
            double hN = _map.HeightAt(east, north + StencilStepMeters);
            double hS = _map.HeightAt(east, north - StencilStepMeters);

            AlpineOutcropModel.AnalyzeStencil(
                hC, hE, hW, hN, hS, StencilStepMeters,
                out double sinSlope, out double laplacianM,
                out double outE, out double outN,
                out double nrmE, out double nrmN, out double nrmU);

            if (sinSlope > cellMaxSlopeSin)
            {
                cellMaxSlopeSin = sinSlope;
            }

            bool inForest = _forests is { Enabled: true }
                && !treeline.OasisOnlyValleyForest
                && hC <= treeline.TimberlineMeters
                && sinSlope <= AlpineTreelineModel.HardCutoffSlopeSin
                && _forests.CanopyHeightAt(east, north) > 0.5;
            double cluster = AlpineOutcropModel.ComputeClusterDensity(east, north);

            AlpineOutcropCandidate cand = hasLith
                ? AlpineOutcropModel.EvaluateCandidate(
                    in treeline, in palette, in lith, hC, sinSlope, laplacianM, cellMaxSlopeSin, itemHash, cluster, inForest, snowLineM)
                : AlpineOutcropModel.EvaluateCandidate(
                    in treeline, in palette, hC, sinSlope, laplacianM, cellMaxSlopeSin, itemHash, cluster, inForest, snowLineM);
            if (!cand.Valid)
            {
                continue;
            }

            float offE = (float)(east - cellCenterE);
            float offN = (float)(north - cellCenterN);
            float minSep = cand.Archetype == AlpineOutcropArchetype.TalusBoulder ? 4.5f : 26.0f;
            float minSepSq = minSep * minSep;
            bool tooClose = false;
            for (int prev = 0; prev < written; prev++)
            {
                float dx = dest[prev].OffsetEastM - offE;
                float dn = dest[prev].OffsetNorthM - offN;
                if (dx * dx + dn * dn < minSepSq) { tooClose = true; break; }
            }
            if (tooClose) continue;

            var primary = new CachedAlpineOutcropItem
            {
                Archetype = cand.Archetype,
                OffsetEastM = offE,
                OffsetNorthM = offN,
                GroundY = (float)hC,
                OutwardE = (float)outE,
                OutwardN = (float)outN,
                NormalE = (float)nrmE,
                NormalN = (float)nrmN,
                NormalU = (float)nrmU,
                EmbedInwardM = (float)cand.EmbedInwardMeters,
                EmbedDownM = (float)cand.EmbedDownMeters,
                YawRad = (float)cand.YawRad,
                NormalTiltWeight = (float)cand.NormalTiltWeight,
                ScaleX = (float)cand.ScaleX,
                ScaleY = (float)cand.ScaleY,
                ScaleZ = (float)cand.ScaleZ,
                AlbedoR = (float)cand.AlbedoLinearR,
                AlbedoG = (float)cand.AlbedoLinearG,
                AlbedoB = (float)cand.AlbedoLinearB,
                RockLayer = (byte)cand.RockLayer,
                HasStrata = cand.HasStrata ? (byte)1 : (byte)0,
                Seed01 = (float)cand.Seed01,
            };
            dest[written++] = primary;

            // Fuse 1 tightly interlocking shoulder crag (or 2 talus boulders) for organic fractured forms.
            if (written < AlpineOutcropCellCache.MaxItemsPerCell)
            {
                int siblings = cand.Archetype == AlpineOutcropArchetype.TalusBoulder ? 2 : 1;
                double strikeE = -outN, strikeN = outE;
                for (int sIdx = 0; sIdx < siblings && written < AlpineOutcropCellCache.MaxItemsPerCell; sIdx++)
                {
                    uint sHash = AlpineOutcropModel.HashCell(gx, gy, itemHash ^ (uint)(sIdx * 4099 + 733));
                    double s0 = AlpineOutcropModel.Hash01(sHash);
                    double s1 = AlpineOutcropModel.Hash01(sHash * 2654435761u);
                    double sideSign = (sIdx & 1) == 0 ? 1.0 : -1.0;
                    double stepAlong = cand.Archetype == AlpineOutcropArchetype.TalusBoulder
                        ? (2.4 + 3.8 * s0) * sideSign
                        : cand.ScaleX * (0.18 + 0.12 * s0) * sideSign;
                    double stepCross = cand.Archetype == AlpineOutcropArchetype.TalusBoulder
                        ? (s1 - 0.5) * 5.0
                        : cand.ScaleZ * (s1 - 0.5) * 0.28;

                    double se = east + strikeE * stepAlong + outE * stepCross;
                    double sn = north + strikeN * stepAlong + outN * stepCross;
                    if (afIndex.IsInAnyClearZone(se, sn, 60.0)
                        || (hasRoadside && _roadsideSnapshot.IsBlocked(se, sn))
                        || (precincts is not null && precincts.Contains(se, sn)))
                        continue;

                    double sh = _map.HeightAt(se, sn);
                    if (IsWaterAt(se, sn, sh) || Math.Abs(sh - hC) > primary.ScaleY * 0.55)
                        continue;

                    float tint = 0.94f + 0.12f * (float)s0;
                    dest[written++] = primary with
                    {
                        OffsetEastM = (float)(se - cellCenterE),
                        OffsetNorthM = (float)(sn - cellCenterN),
                        GroundY = (float)sh,
                        YawRad = primary.YawRad + ((float)s0 - 0.5f) * 1.10f,
                        ScaleX = primary.ScaleX * (0.64f + 0.30f * (float)s1),
                        ScaleY = primary.ScaleY * (0.58f + 0.30f * (float)s0),
                        ScaleZ = primary.ScaleZ * (0.66f + 0.26f * (float)s1),
                        AlbedoR = Math.Clamp(primary.AlbedoR * tint, 0.025f, 0.65f),
                        AlbedoG = Math.Clamp(primary.AlbedoG * tint, 0.025f, 0.65f),
                        AlbedoB = Math.Clamp(primary.AlbedoB * tint, 0.025f, 0.65f),
                    };
                }
            }
        }

        Vec3 gOrigin = default, gEast = default, gUp = default, gNorth = default;
        if (_globe is { } globe && written > 0)
        {
            GlobeGeodesy.Frame surface = globe.SurfaceAt(cellCenterE, cellCenterN);
            gOrigin = surface.Origin;
            gEast = surface.East;
            gUp = surface.Up;
            gNorth = surface.North;
        }

        _cellCache.CommitCell(
            slot, gx, gy, cacheRev,
            isEmpty: written == 0,
            cellCenterE, cellCenterN, written,
            gOrigin, gEast, gUp, gNorth);
    }

    private static Basis BuildOutcropLocalBasis(in CachedAlpineOutcropItem item)
    {
        // For wall-hugging archetypes, orient local +Z prow toward downslope outward direction (outE, -outN)
        // plus subtle dihedral yaw jitter; for boulders/summit teeth, YawRad is full [0..2pi].
        float yaw = item.Archetype is AlpineOutcropArchetype.CliffButtress
            or AlpineOutcropArchetype.StratifiedLedge
            or AlpineOutcropArchetype.MoorCrag
            ? MathF.Atan2(item.OutwardE, -item.OutwardN) + item.YawRad
            : item.YawRad;

        Vector3 slopeNormal = new(item.NormalE, item.NormalU, -item.NormalN);
        Vector3 up = Vector3.Up.Lerp(slopeNormal, item.NormalTiltWeight).Normalized();
        Vector3 refForward = new(MathF.Sin(yaw), 0.0f, MathF.Cos(yaw));
        Vector3 right = up.Cross(refForward);
        if (right.LengthSquared() < 1e-6f)
        {
            right = Vector3.Right;
        }
        else
        {
            right = right.Normalized();
        }

        Vector3 forward = right.Cross(up).Normalized();
        return new Basis(right * item.ScaleX, up * item.ScaleY, forward * item.ScaleZ);
    }

    private GeoLinearizer BuildGeoLinearizer(double focusE, double focusN)
    {
        const double delta = 2000.0;
        (double lon0, double lat0) = ResolveExactLonLat(focusE, focusN);
        (double lonE, double latE) = ResolveExactLonLat(focusE + delta, focusN);
        (double lonN, double latN) = ResolveExactLonLat(focusE, focusN + delta);
        return new GeoLinearizer
        {
            RefE = focusE,
            RefN = focusN,
            Lon0 = lon0,
            Lat0 = lat0,
            DLonDE = (lonE - lon0) / delta,
            DLonDN = (lonN - lon0) / delta,
            DLatDE = (latE - lat0) / delta,
            DLatDN = (latN - lat0) / delta,
        };
    }

    private (double LonDeg, double LatDeg) ResolveExactLonLat(double east, double north)
    {
        if (_globe is not null)
        {
            _globe.SurfaceAt(east, north, out Vector2 geoUv);
            return (geoUv.X, -geoUv.Y);
        }

        try
        {
            TerrainOrigin origin = _map.Meta.Origin;
            GlobeGeodesy.Geodetic p = GlobeGeodesy.Unproject(origin.Easting + east, origin.Northing + north);
            return (p.Longitude / GlobeGeodesy.Degrees, p.Latitude / GlobeGeodesy.Degrees);
        }
        catch
        {
            return ForestSpeciesCatalog.ApproxLonLatFromLocalMeters(east, north);
        }
    }

    private bool IsWaterAt(double east, double north, double ground)
    {
        if (_waterMask is not null)
        {
            WaterClass wc = _waterMask.ClassAt(east, north);
            if (wc == WaterClass.Water || (wc == WaterClass.Unknown && ground <= 0.5))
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

        return _carvedTerrain is not null && _carvedTerrain.IsNearRiver(east, north, 6.0);
    }

    private static void WriteInstance(
        float[] buf, int index, in Transform3D tf, float r, float g, float b, float a)
    {
        int i = index * Stride;
        Basis m = tf.Basis;
        Vector3 o = tf.Origin;
        buf[i + 0] = m.Row0.X;
        buf[i + 1] = m.Row0.Y;
        buf[i + 2] = m.Row0.Z;
        buf[i + 3] = o.X;
        buf[i + 4] = m.Row1.X;
        buf[i + 5] = m.Row1.Y;
        buf[i + 6] = m.Row1.Z;
        buf[i + 7] = o.Y;
        buf[i + 8] = m.Row2.X;
        buf[i + 9] = m.Row2.Y;
        buf[i + 10] = m.Row2.Z;
        buf[i + 11] = o.Z;
        buf[i + 12] = r;
        buf[i + 13] = g;
        buf[i + 14] = b;
        buf[i + 15] = a;
    }
}
