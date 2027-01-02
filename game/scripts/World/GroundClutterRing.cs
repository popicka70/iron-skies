using System;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Camera-centered, zero-stall GPU-instanced low-altitude ground clutter ring
/// (&lt; 270 m AGL, Spec 0044 B1-W4 / Spec 0135 / ADR-0066 Pillar 3).
/// Preserves full <c>MaxGrass = 14,000</c> density and graded airfield verge grass while
/// caching 16 m cell slices, using O(1) <see cref="AirfieldSpatialIndex"/> hard-surface
/// culling, per-cell corner slope/tangent evaluation, background worker generation into
/// double-buffered staging arrays, and cached-RID <see cref="RenderingServer.MultimeshSetBuffer"/>
/// commits (&lt;= 1.0 ms main-thread p99).
/// </summary>
public sealed partial class GroundClutterRing : Node3D
{
    private const int MaxGrass = 14000;
    private const int MaxRocks = 600;
    private const int Stride = 16; // Transform3D (12) + CustomData (4)

    private static readonly Aabb SharedRingAabb = new(
        new Vector3(-260.0f, -650.0f, -260.0f),
        new Vector3(520.0f, 1300.0f, 520.0f));

    private static readonly StringName ParamWindDir = "wind_dir";
    private static readonly StringName ParamWindStrength = "wind_strength";
    private static readonly StringName ParamWindTime = "wind_time";
    private static readonly StringName ParamAglFade = "agl_fade";
    private static readonly StringName ParamNightGain = "night_gain";
    private static readonly StringName ParamSunSss = "sun_sss_strength";

    private sealed class ClutterBuildJob(GroundClutterRing owner) : IThreadPoolWorkItem
    {
        public int CenterGx;
        public int CenterGy;
        public double FocusE;
        public double FocusN;
        public int CacheRevision;
        public int WriteBufferIdx;
        public AirfieldSpatialIndex AirfieldIndex = null!;

        public void Execute() => owner.ExecuteBuildJob(this);
    }

    private ITerrainSource _map = null!;
    private IGroundSurface? _gradedGround;
    private GlobeRender? _globe;
    private WaterMask? _waterMask;
    private WaterwayData? _waterways;
    private CarvedTerrain? _carvedTerrain;
    private StructureStreamer? _structures;
    private ForestStreamer? _forests;

    private MultiMesh? _grassMultiMesh;
    private MultiMeshInstance3D? _grassNode;
    private Rid _grassMmRid;
    private int _grassVisibleCount;
    private MultiMesh? _rockMultiMesh;
    private MultiMeshInstance3D? _rockNode;
    private Rid _rockMmRid;
    private int _rockVisibleCount;
    private ShaderMaterial? _grassMaterial;
    private ShaderMaterial? _rockMaterial;

    private readonly float[][] _grassBuffers = [new float[MaxGrass * Stride], new float[MaxGrass * Stride]];
    private readonly float[][] _rockBuffers = [new float[MaxRocks * Stride], new float[MaxRocks * Stride]];
    private readonly GroundClutterCellCache _cellCache = new();
    private readonly StructureStreamer.RoadsideExclusionSnapshot _roadsideSnapshot = new();
    private ClutterBuildJob _buildJob = null!;

    private int _frontBufferIdx;
    private int _workerBusy;
    private int _completedReady;
    private int _completedBufferIdx;
    private int _completedGrassCount;
    private int _completedRockCount;
    private double _completedFocusE;
    private double _completedFocusN;
    private bool _disposed;

    private bool _enabled;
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
    private double _windTime;
    private double _windSpeedMs;
    private float _lastSss = float.NaN;
    private float _lastNightGain = float.NaN;
    private Vector2 _lastWindDir;
    private float _lastWindStrength = float.NaN;
    private readonly float[] _mainThreadSamplesMs = new float[512];
    private int _mainThreadSampleWrite;
    private int _mainThreadSampleCount;
    private int _workerCommitCount;
    private double _maxMainThreadMs;

    public bool Enabled => _enabled;
    public int WorkerCommitCount => _workerCommitCount;
    public int GrassVisibleCount => _grassVisibleCount;
    public int RockVisibleCount => _rockVisibleCount;

    public void GetMainThreadTimingSummary(out int commits, out double p50Ms, out double p99Ms, out double maxMs)
    {
        commits = _workerCommitCount;
        maxMs = _maxMainThreadMs;
        int n = _mainThreadSampleCount;
        if (n == 0)
        {
            p50Ms = 0.0;
            p99Ms = 0.0;
            return;
        }

        float[] copy = new float[n];
        Array.Copy(_mainThreadSamplesMs, 0, copy, 0, n);
        Array.Sort(copy);
        p50Ms = copy[n / 2];
        p99Ms = copy[Math.Min(n - 1, (int)(n * 0.99))];
    }

    private void RecordMainThreadMs(double ms)
    {
        if (ms > _maxMainThreadMs) _maxMainThreadMs = ms;
        _mainThreadSamplesMs[_mainThreadSampleWrite] = (float)ms;
        _mainThreadSampleWrite = (_mainThreadSampleWrite + 1) % _mainThreadSamplesMs.Length;
        if (_mainThreadSampleCount < _mainThreadSamplesMs.Length) _mainThreadSampleCount++;
    }

    internal void Build(
        ITerrainSource map,
        WaterMask? waterMask,
        WaterwayData? waterways,
        CarvedTerrain? carvedTerrain,
        StructureStreamer? structures,
        ForestStreamer? forests,
        GlobeRender? globe,
        bool enabled,
        IGroundSurface? gradedGround = null)
    {
        _map = map;
        _gradedGround = gradedGround;
        _waterMask = waterMask;
        _waterways = waterways;
        _carvedTerrain = carvedTerrain;
        _structures = structures;
        _forests = forests;
        _globe = globe;
        _buildJob = new ClutterBuildJob(this);
        _enabled = enabled && DisplayServer.GetName() != "headless";
        if (!_enabled)
        {
            Visible = false;
            return;
        }

        Texture2D? atlas = LoadAtlasPng("res://assets/clutter/clutter_atlas.png");
        if (atlas is null)
        {
            _enabled = false;
            Visible = false;
            return;
        }

        var grassShader = GD.Load<Shader>("res://assets/shaders/ground_clutter.gdshader");
        var rockShader = GD.Load<Shader>("res://assets/shaders/ground_clutter_rock.gdshader");
        _grassMaterial = new ShaderMaterial { Shader = grassShader };
        _grassMaterial.SetShaderParameter("albedo_tex", atlas);
        _rockMaterial = new ShaderMaterial { Shader = rockShader };

        ArrayMesh grassMesh = BuildGrassTuftMesh(_grassMaterial);
        ArrayMesh rockMesh = BuildRockMesh(_rockMaterial);

        _grassMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = false,
            UseCustomData = true,
            Mesh = grassMesh,
            InstanceCount = MaxGrass,
            VisibleInstanceCount = 0,
            CustomAabb = SharedRingAabb,
        };
        _grassMmRid = _grassMultiMesh.GetRid();
        _grassNode = new MultiMeshInstance3D
        {
            Name = "ClutterGrass",
            Multimesh = _grassMultiMesh,
            CustomAabb = SharedRingAabb,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            Visible = false,
        };
        AddChild(_grassNode);

        _rockMultiMesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = false,
            UseCustomData = true,
            Mesh = rockMesh,
            InstanceCount = MaxRocks,
            VisibleInstanceCount = 0,
            CustomAabb = SharedRingAabb,
        };
        _rockMmRid = _rockMultiMesh.GetRid();
        _rockNode = new MultiMeshInstance3D
        {
            Name = "ClutterRocks",
            Multimesh = _rockMultiMesh,
            CustomAabb = SharedRingAabb,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            Visible = false,
        };
        AddChild(_rockNode);

        Visible = false;
        SetProcess(false);
    }

    internal void SetScenerySources(StructureStreamer? structures, ForestStreamer? forests)
    {
        _structures = structures;
        _forests = forests;
        _lastStructureRoadsideRev = -1;
        _snapshotRoadsideRev = -1;
        _cacheRevision++;
        _hasCell = false;
    }

    internal void OnUniversalAnchorRebased()
    {
        _cacheRevision++;
        _hasCell = false;
        _hasPendingRequest = false;
    }

    public override void _ExitTree()
    {
        Volatile.Write(ref _disposed, true);
    }

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("clutter");
        TickWind(delta);
        long t0 = System.Diagnostics.Stopwatch.GetTimestamp();
        bool committed = CommitCompletedWorkerBuild();
        if (_hasPendingRequest && Volatile.Read(ref _workerBusy) == 0)
        {
            TryDispatchBuildWorker();
        }
        if (committed)
        {
            RecordMainThreadMs(System.Diagnostics.Stopwatch.GetElapsedTime(t0).TotalMilliseconds);
        }
    }

    public void SetLighting(float sunElevationDeg)
    {
        if (!_enabled)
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
        _grassMaterial?.SetShaderParameter(ParamNightGain, nightGain);
        _rockMaterial?.SetShaderParameter(ParamNightGain, nightGain);
    }

    public void SetWindParams(double speedMs, double fromDeg)
    {
        if (!_enabled)
        {
            return;
        }

        _windSpeedMs = Math.Clamp(speedMs, 0.0, 35.0);
        float strength = (float)(0.045 + 0.012 * _windSpeedMs);
        double rad = fromDeg * (Math.PI / 180.0);
        var dir = new Vector2(-(float)Math.Sin(rad), (float)Math.Cos(rad));

        if (MathF.Abs(strength - _lastWindStrength) > 0.002f
            || (dir - _lastWindDir).LengthSquared() > 1e-4f)
        {
            _lastWindDir = dir;
            _lastWindStrength = strength;
            _grassMaterial?.SetShaderParameter(ParamWindDir, dir);
            _grassMaterial?.SetShaderParameter(ParamWindStrength, strength);
        }
    }

    public void TickWind(double delta)
    {
        if (!_enabled || !Visible)
        {
            return;
        }

        _windTime = (_windTime + delta * (0.9 + 0.05 * _windSpeedMs)) % 4096.0;
        _grassMaterial?.SetShaderParameter(ParamWindTime, (float)_windTime);
    }

    /// <summary>Share of the light through leaves that the clouds leave.</summary>
    public void SetSssScale(float sssScale, bool force = false)
    {
        if (!_enabled)
        {
            return;
        }

        if (!force && MathF.Abs(sssScale - _lastSss) < 1e-4f)
        {
            return;
        }

        _lastSss = sssScale;
        _grassMaterial?.SetShaderParameter(ParamSunSss, 0.26f * sssScale);
    }

    public void UpdateFocus(double east, double north, double altitudeMslM)
    {
        if (!_enabled || _grassNode is null || _rockNode is null)
        {
            return;
        }

        long t0 = System.Diagnostics.Stopwatch.GetTimestamp();
        CommitCompletedWorkerBuild();

        double ground = _map.HeightAt(east, north);
        double agl = Math.Max(0.0, altitudeMslM - ground);
        float fade = (float)GroundClutterModel.ComputeAglFade(agl);
        if (fade <= 0.005f)
        {
            if (Visible)
            {
                Visible = false;
                _grassNode.Visible = false;
                _rockNode.Visible = false;
                SetProcess(false);
            }
            _lastAglFade = 0.0f;
            RecordMainThreadMs(System.Diagnostics.Stopwatch.GetElapsedTime(t0).TotalMilliseconds);
            return;
        }

        if (!Visible)
        {
            Visible = true;
            SetProcess(true);
            if (_grassVisibleCount > 0) _grassNode.Visible = true;
            if (_rockVisibleCount > 0) _rockNode.Visible = true;
        }
        if (MathF.Abs(fade - _lastAglFade) > 0.01f)
        {
            _lastAglFade = fade;
            _grassMaterial?.SetShaderParameter(ParamAglFade, fade);
            _rockMaterial?.SetShaderParameter(ParamAglFade, fade);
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

        int gx = GroundClutterModel.CellIndex(east);
        int gy = GroundClutterModel.CellIndex(north);
        if (_hasCell && gx == _lastCellX && gy == _lastCellY && !inputsChanged)
        {
            if (_hasPendingRequest && Volatile.Read(ref _workerBusy) == 0)
            {
                TryDispatchBuildWorker();
            }
            RecordMainThreadMs(System.Diagnostics.Stopwatch.GetElapsedTime(t0).TotalMilliseconds);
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
        TryDispatchBuildWorker();
        RecordMainThreadMs(System.Diagnostics.Stopwatch.GetElapsedTime(t0).TotalMilliseconds);
    }

    private void TryDispatchBuildWorker()
    {
        if (!_hasPendingRequest || Volatile.Read(ref _disposed))
        {
            return;
        }

        if (Interlocked.CompareExchange(ref _workerBusy, 1, 0) != 0)
        {
            return;
        }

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
        _buildJob.AirfieldIndex = _lastAirfieldIndex ?? Airfield.RegisteredSpatialIndex;
        ThreadPool.UnsafeQueueUserWorkItem(_buildJob, preferLocal: false);
    }

    private bool CommitCompletedWorkerBuild()
    {
        if (Interlocked.Exchange(ref _completedReady, 0) == 0)
        {
            return false;
        }

        if (_grassNode is null || _rockNode is null || Volatile.Read(ref _disposed))
        {
            return false;
        }

        int bufIdx = _completedBufferIdx;
        int grassCount = _completedGrassCount;
        int rockCount = _completedRockCount;
        double focusE = _completedFocusE;
        double focusN = _completedFocusN;
        _frontBufferIdx = bufIdx;
        _workerCommitCount++;

        if (_globe is { } globe)
        {
            globe.Place(_grassNode, focusE, focusN, exactMesh: true);
            globe.Place(_rockNode, focusE, focusN, exactMesh: true);
        }
        else
        {
            var flatOrigin = new Vector3((float)focusE, 0.0f, -(float)focusN);
            _grassNode.Position = flatOrigin;
            _rockNode.Position = flatOrigin;
        }

        if (grassCount > 0)
        {
            RenderingServer.MultimeshSetBuffer(_grassMmRid, _grassBuffers[bufIdx]);
            if (grassCount != _grassVisibleCount)
            {
                RenderingServer.MultimeshSetVisibleInstances(_grassMmRid, grassCount);
                _grassVisibleCount = grassCount;
            }
            if (Visible && !_grassNode.Visible)
            {
                _grassNode.Visible = true;
            }
        }
        else
        {
            if (_grassVisibleCount != 0)
            {
                RenderingServer.MultimeshSetVisibleInstances(_grassMmRid, 0);
                _grassVisibleCount = 0;
            }
            if (_grassNode.Visible)
            {
                _grassNode.Visible = false;
            }
        }

        if (rockCount > 0)
        {
            RenderingServer.MultimeshSetBuffer(_rockMmRid, _rockBuffers[bufIdx]);
            if (rockCount != _rockVisibleCount)
            {
                RenderingServer.MultimeshSetVisibleInstances(_rockMmRid, rockCount);
                _rockVisibleCount = rockCount;
            }
            if (Visible && !_rockNode.Visible)
            {
                _rockNode.Visible = true;
            }
        }
        else
        {
            if (_rockVisibleCount != 0)
            {
                RenderingServer.MultimeshSetVisibleInstances(_rockMmRid, 0);
                _rockVisibleCount = 0;
            }
            if (_rockNode.Visible)
            {
                _rockNode.Visible = false;
            }
        }
        return true;
    }

    private void ExecuteBuildJob(ClutterBuildJob job)
    {
        try
        {
            if (Volatile.Read(ref _disposed))
            {
                return;
            }

            float[] grassBuf = _grassBuffers[job.WriteBufferIdx];
            float[] rockBuf = _rockBuffers[job.WriteBufferIdx];
            BuildRingIntoBuffers(
                job.CenterGx, job.CenterGy, job.FocusE, job.FocusN,
                job.CacheRevision, job.AirfieldIndex,
                grassBuf, rockBuf,
                out int grassCount, out int rockCount);

            if (!Volatile.Read(ref _disposed))
            {
                _completedBufferIdx = job.WriteBufferIdx;
                _completedGrassCount = grassCount;
                _completedRockCount = rockCount;
                _completedFocusE = job.FocusE;
                _completedFocusN = job.FocusN;
                Volatile.Write(ref _completedReady, 1);
            }
        }
        catch (Exception error)
        {
            GD.PushWarning($"[clutter] async rim build failed: {error.Message}");
        }
        finally
        {
            Volatile.Write(ref _workerBusy, 0);
        }
    }

    private void BuildRingIntoBuffers(
        int centerGx,
        int centerGy,
        double focusE,
        double focusN,
        int cacheRev,
        AirfieldSpatialIndex afIndex,
        float[] grassBuf,
        float[] rockBuf,
        out int grassCount,
        out int rockCount)
    {
        GlobeGeodesy.Frame? anchor = _globe?.UnitAt(focusE, focusN).Basis;
        grassCount = 0;
        rockCount = 0;

        const double maxDistSq = GroundClutterModel.RingRadiusMeters * GroundClutterModel.RingRadiusMeters;
        const double outerCellDistSq = (GroundClutterModel.RingRadiusMeters + 16.0) * (GroundClutterModel.RingRadiusMeters + 16.0);
        const int r = GroundClutterModel.GridRadiusCells;
        const double grid = GroundClutterModel.GridSizeMeters;
        bool hasRoadside = _structures is { IsEnabled: true };

        for (int dy = -r; dy <= r; dy++)
        {
            int gy = centerGy + dy;
            double cellBaseN = gy * grid;
            for (int dx = -r; dx <= r; dx++)
            {
                int gx = centerGx + dx;
                double cellCenterE = gx * grid + grid * 0.5;
                double cellCenterN = cellBaseN + grid * 0.5;
                double deCenter = cellCenterE - focusE;
                double dnCenter = cellCenterN - focusN;
                double centerDistSq = deCenter * deCenter + dnCenter * dnCenter;
                if (centerDistSq > outerCellDistSq)
                {
                    continue;
                }

                if (!_cellCache.TryGetCell(gx, gy, cacheRev, out int slot))
                {
                    PopulateCellSlice(slot, gx, gy, cacheRev, cellCenterE, cellCenterN, afIndex, hasRoadside);
                }

                ref readonly CachedClutterCell cell = ref _cellCache.GetCellRef(slot);
                if (cell.IsWaterCell || cell.ItemCount <= 0)
                {
                    continue;
                }

                int tierLimit = GroundClutterModel.ItemsPerCellForDistance(
                    centerDistSq, cell.InForest, cell.InAirfieldClear);
                ReadOnlySpan<CachedClutterItem> items = _cellCache.GetActiveItems(slot);

                // Compute per-cell tangent basis in anchor space ONCE per cell (instead of per tuft).
                bool isGlobe = anchor.HasValue;
                Vector3 cellOriginInAnchor = Vector3.Zero;
                Vector3 cellAxisEast = Vector3.Right;
                Vector3 cellAxisUp = Vector3.Up;
                Vector3 cellAxisNegNorth = Vector3.Back;
                Basis cellAxes = Basis.Identity;
                float flatCellOffsetE = (float)(cell.CellCenterE - focusE);
                float flatCellOffsetN = (float)(cell.CellCenterN - focusN);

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
                    ref readonly CachedClutterItem item = ref items[i];
                    if (item.ItemIndex >= tierLimit)
                    {
                        break;
                    }

                    double de = deCenter + item.OffsetEastM;
                    double dn = dnCenter + item.OffsetNorthM;
                    if (de * de + dn * dn > maxDistSq)
                    {
                        continue;
                    }

                    if (item.IsRock)
                    {
                        if (rockCount >= MaxRocks)
                        {
                            continue;
                        }

                        Basis localBasis = Basis.Identity.Rotated(Vector3.Up, item.YawRad)
                            .Scaled(new Vector3(item.ScaleX, item.ScaleY, item.ScaleZ));
                        Transform3D tf = isGlobe
                            ? new Transform3D(
                                cellAxes * localBasis,
                                cellOriginInAnchor
                                    + cellAxisEast * item.OffsetEastM
                                    - cellAxisNegNorth * item.OffsetNorthM
                                    + cellAxisUp * item.GroundY)
                            : new Transform3D(
                                localBasis,
                                new Vector3(
                                    flatCellOffsetE + item.OffsetEastM,
                                    item.GroundY,
                                    -(flatCellOffsetN + item.OffsetNorthM)));
                        WriteInstance(rockBuf, rockCount, in tf, item.Phase, 0.0f, item.HueShift);
                        rockCount++;
                    }
                    else
                    {
                        if (grassCount >= MaxGrass)
                        {
                            continue;
                        }

                        Basis localBasis = Basis.Identity.Rotated(Vector3.Up, item.YawRad)
                            .Scaled(new Vector3(item.ScaleX, item.ScaleY, item.ScaleZ));
                        Transform3D tf = isGlobe
                            ? new Transform3D(
                                cellAxes * localBasis,
                                cellOriginInAnchor
                                    + cellAxisEast * item.OffsetEastM
                                    - cellAxisNegNorth * item.OffsetNorthM
                                    + cellAxisUp * item.GroundY)
                            : new Transform3D(
                                localBasis,
                                new Vector3(
                                    flatCellOffsetE + item.OffsetEastM,
                                    item.GroundY,
                                    -(flatCellOffsetN + item.OffsetNorthM)));
                        WriteInstance(grassBuf, grassCount, in tf, item.Phase, (int)item.Category / 4.0f, item.HueShift);
                        grassCount++;
                    }
                }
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
        AirfieldSpatialIndex afIndex,
        bool hasRoadside)
    {
        const double grid = GroundClutterModel.GridSizeMeters;
        double baseE = gx * grid;
        double baseN = gy * grid;

        bool cellInAirfieldClear = afIndex.IsInAnyClearZone(cellCenterE, cellCenterN, 24.0);
        double h00 = _map.HeightAt(baseE, baseN);
        double h10 = _map.HeightAt(baseE + grid, baseN);
        double h01 = _map.HeightAt(baseE, baseN + grid);
        double h11 = _map.HeightAt(baseE + grid, baseN + grid);
        double centerGround = 0.25 * (h00 + h10 + h01 + h11);

        if (IsWaterAt(cellCenterE, cellCenterN, centerGround))
        {
            _cellCache.CommitCell(slot, gx, gy, cacheRev, isWaterCell: true,
                inForest: false, inAirfieldClear: cellInAirfieldClear,
                cellCenterE, cellCenterN, itemCount: 0);
            return;
        }

        bool inForest = !cellInAirfieldClear
            && _forests is { Enabled: true }
            && _forests.CanopyHeightAt(cellCenterE, cellCenterN) > 1.0;

        // Pre-sample graded airfield corners once per airfield-verge cell instead of per tuft.
        double g00 = h00, g10 = h10, g01 = h01, g11 = h11;
        if (cellInAirfieldClear && _gradedGround is not null)
        {
            g00 = Math.Max(h00, _gradedGround.HeightAt(baseE, baseN));
            g10 = Math.Max(h10, _gradedGround.HeightAt(baseE + grid, baseN));
            g01 = Math.Max(h01, _gradedGround.HeightAt(baseE, baseN + grid));
            g11 = Math.Max(h11, _gradedGround.HeightAt(baseE + grid, baseN + grid));
        }

        bool isAridDesert = false;
        if (_globe is not null)
        {
            _globe.SurfaceAt(cellCenterE, cellCenterN, out Vector2 geoUv);
            double lonDeg = geoUv.X;
            double latDeg = -geoUv.Y;
            isAridDesert = GlobalBiomeModel.IsAridGroundClutter(lonDeg, latDeg);
        }
        LandmarkPrecincts? precincts = _structures?.Precincts;

        double slopeSin = GroundClutterCellCache.EstimateCellSlopeSin(h00, h10, h01, h11, grid);
        uint cellHash = GroundClutterModel.HashCell(gx, gy, 0x1944u);
        int maxItems = GroundClutterModel.ItemsPerCellForDistance(0.0, inForest, cellInAirfieldClear);
        Span<CachedClutterItem> dest = _cellCache.GetItemsSpan(slot);
        int written = 0;

        for (int k = 0; k < maxItems && written < GroundClutterCellCache.MaxItemsPerCell; k++)
        {
            uint itemHash = GroundClutterModel.HashCell(gx, gy, (uint)(k * 37 + 11));
            double u = (itemHash & 0xFFFu) / 4096.0;
            double v = ((itemHash >> 12) & 0xFFFu) / 4096.0;
            double east = baseE + u * grid;
            double north = baseN + v * grid;

            bool onAirfieldVerge = cellInAirfieldClear && afIndex.IsInAnyClearZone(east, north, 16.0);
            if (onAirfieldVerge && afIndex.IsOnAnyAirfieldHardSurface(east, north))
            {
                continue;
            }

            if ((hasRoadside && _roadsideSnapshot.IsBlocked(east, north))
                || (precincts is not null && precincts.Contains(east, north)))
            {
                continue;
            }

            double rawGround = GroundClutterCellCache.BilinearHeight(h00, h10, h01, h11, u, v);
            if (IsWaterAt(east, north, rawGround))
            {
                continue;
            }

            double ground = onAirfieldVerge && _gradedGround is not null
                ? GroundClutterCellCache.BilinearHeight(g00, g10, g01, g11, u, v)
                : rawGround;

            ClutterCategory cat = onAirfieldVerge
                ? ClutterCategory.MeadowGrass
                : GroundClutterModel.Classify(ground, slopeSin, itemHash);
            float yaw = (float)((((itemHash >> 20) & 0xFFFu) / 4096.0) * (Math.PI * 2.0));
            float phase = ((itemHash >> 8) & 0xFFu) / 255.0f;
            float hueShift = ((((itemHash >> 16) & 0xFFu) / 255.0f) - 0.5f) * 2.0f;

            if (isAridDesert && cat != ClutterCategory.Rock)
            {
                continue;
            }

            if (cat == ClutterCategory.Rock)
            {
                float s = 0.65f + 0.85f * ((cellHash & 0xFFu) / 255.0f);
                dest[written++] = new CachedClutterItem
                {
                    ItemIndex = (byte)k,
                    Category = cat,
                    IsRock = true,
                    OffsetEastM = (float)(east - cellCenterE),
                    OffsetNorthM = (float)(north - cellCenterN),
                    GroundY = (float)ground - 0.12f,
                    YawRad = yaw,
                    Phase = phase,
                    HueShift = hueShift,
                    ScaleX = s * 1.15f,
                    ScaleY = s * 0.72f,
                    ScaleZ = s,
                };
            }
            else
            {
                float sx, sy, sz;
                if (onAirfieldVerge)
                {
                    sx = sz = 0.72f + 0.36f * phase;
                    sy = 0.36f + 0.26f * ((itemHash & 0xFFu) / 255.0f);
                }
                else
                {
                    float s = cat == ClutterCategory.ShrubBush
                        ? (0.95f + 0.70f * phase)
                        : (0.72f + 0.44f * phase);
                    sx = sz = s * 1.02f;
                    sy = s * 0.88f;
                }

                dest[written++] = new CachedClutterItem
                {
                    ItemIndex = (byte)k,
                    Category = cat,
                    IsRock = false,
                    OffsetEastM = (float)(east - cellCenterE),
                    OffsetNorthM = (float)(north - cellCenterN),
                    GroundY = (float)ground - 0.04f,
                    YawRad = yaw,
                    Phase = phase,
                    HueShift = hueShift,
                    ScaleX = sx,
                    ScaleY = sy,
                    ScaleZ = sz,
                };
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
            slot, gx, gy, cacheRev, isWaterCell: false,
            inForest, cellInAirfieldClear, cellCenterE, cellCenterN,
            written, gOrigin, gEast, gUp, gNorth);
    }

    private static void WriteInstance(
        float[] buf, int index, in Transform3D tf, float phase, float cellNorm, float hueShift)
    {
        int i = index * Stride;
        Basis b = tf.Basis;
        Vector3 o = tf.Origin;
        buf[i + 0] = b.Row0.X;
        buf[i + 1] = b.Row0.Y;
        buf[i + 2] = b.Row0.Z;
        buf[i + 3] = o.X;
        buf[i + 4] = b.Row1.X;
        buf[i + 5] = b.Row1.Y;
        buf[i + 6] = b.Row1.Z;
        buf[i + 7] = o.Y;
        buf[i + 8] = b.Row2.X;
        buf[i + 9] = b.Row2.Y;
        buf[i + 10] = b.Row2.Z;
        buf[i + 11] = o.Z;
        buf[i + 12] = phase;
        buf[i + 13] = cellNorm;
        buf[i + 14] = hueShift;
        buf[i + 15] = 0.0f;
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

        return _carvedTerrain is not null && _carvedTerrain.IsNearRiver(east, north, 4.0);
    }

    private static Texture2D? LoadAtlasPng(string path)
    {
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        byte[] bytes = FileAccess.GetFileAsBytes(path);
        if (bytes.Length == 0)
        {
            return null;
        }

        var img = new Image();
        if (img.LoadPngFromBuffer(bytes) != Error.Ok)
        {
            return null;
        }

        img.GenerateMipmaps();
        return ImageTexture.CreateFromImage(img);
    }

    private static ArrayMesh BuildGrassTuftMesh(Material material)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        const float w = 1.45f;
        const float h = 0.92f;
        for (int p = 0; p < 3; p++)
        {
            float ang = p * (MathF.PI / 3.0f);
            float cx = MathF.Cos(ang) * (w * 0.5f);
            float cz = MathF.Sin(ang) * (w * 0.5f);
            Vector3 a = new(-cx, 0.0f, -cz);
            Vector3 b = new(cx, 0.0f, cz);
            Vector3 c = new(cx, h, cz);
            Vector3 d = new(-cx, h, -cz);

            AddVert(tool, a, new Vector2(0, 1));
            AddVert(tool, b, new Vector2(1, 1));
            AddVert(tool, c, new Vector2(1, 0));
            AddVert(tool, a, new Vector2(0, 1));
            AddVert(tool, c, new Vector2(1, 0));
            AddVert(tool, d, new Vector2(0, 0));
        }

        ArrayMesh mesh = tool.Commit();
        if (mesh.GetSurfaceCount() > 0)
        {
            mesh.SurfaceSetMaterial(0, material);
        }
        return mesh;
    }

    private static ArrayMesh BuildRockMesh(Material material)
    {
        var tool = new SurfaceTool();
        tool.Begin(Mesh.PrimitiveType.Triangles);

        Vector3 top = new(0.08f, 0.65f, -0.05f);
        Vector3[] ring =
        {
            new(-0.72f, 0.02f, -0.45f),
            new( 0.05f, 0.04f, -0.78f),
            new( 0.74f, 0.00f, -0.32f),
            new( 0.68f, 0.03f,  0.48f),
            new(-0.08f, 0.02f,  0.76f),
            new(-0.70f, 0.00f,  0.34f),
        };
        Vector3 baseCenter = new(0.0f, -0.15f, 0.0f);

        for (int i = 0; i < 6; i++)
        {
            int next = (i + 1) % 6;
            Vector3 a = ring[i];
            Vector3 b = ring[next];
            Vector3 n = (b - a).Cross(top - a).Normalized();
            tool.SetNormal(n);
            tool.AddVertex(a);
            tool.AddVertex(top);
            tool.AddVertex(b);

            tool.SetNormal(Vector3.Down);
            tool.AddVertex(b);
            tool.AddVertex(baseCenter);
            tool.AddVertex(a);
        }

        ArrayMesh mesh = tool.Commit();
        if (mesh.GetSurfaceCount() > 0)
        {
            mesh.SurfaceSetMaterial(0, material);
        }
        return mesh;
    }

    private static void AddVert(SurfaceTool tool, Vector3 pos, Vector2 uv)
    {
        tool.SetNormal(Vector3.Up);
        tool.SetUV(uv);
        tool.AddVertex(pos);
    }
}
