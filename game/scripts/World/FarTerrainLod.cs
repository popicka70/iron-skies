using System;
using System.Buffers;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// World-aligned nested CDLOD clipmap for the far terrain out to the visible horizon.
///
/// Replaces the camera-moving polar mesh with concentric square rings snapped to world-space
/// grid multiples (400 m → 800 m → 1,600 m → 3,200 m → 6,400 m …). Because vertices stay
/// fixed on world coordinates across focus shifts, distant mountain ridges never swim or
/// reshape during flight. Each ring uses skyline/crest-preserving height sampling
/// (<see cref="TerrainLodMath.SampleCrestAndNormal"/>) and stores exact parent-triangle
/// geomorph deltas in <c>CUSTOM0</c>/<c>CUSTOM1</c> so every ring boundary morphs smoothly
/// (<c>m = 0 → 1</c>) with zero T-junctions and zero pops in both flat and <c>--globe</c> modes.
///
/// Each clipmap ring owns its own land <see cref="MeshInstance3D"/> and optional globe sea
/// <see cref="MeshInstance3D"/>, tracked by an independent signature so outer rings are not
/// rebuilt or re-uploaded when only inner rings shift. Heights are sampled incrementally with
/// a per-ring world-grid sample cache; mesh assembly and globe projection run on one background
/// thread producing raw CPU arrays (never calling <c>RenderingServer</c>/<c>ArrayMesh</c> APIs
/// from the worker thread), and the main thread commits at most one ring upload per frame.
/// </summary>
public sealed partial class FarTerrainLod : Node3D
{
    /// <summary>Inside the 10 km near-chunk disc; hidden overlap plus a skirt.</summary>
    public const double InnerRadiusMeters = TerrainLodMath.FarInnerCutoutMeters;

    public const double MinOuterRadiusMeters = 30_000.0;
    public const double MaxOuterRadiusMeters = 200_000.0;
    internal const double HorizonProbeRadiusMeters = 380_000.0;

    private const int MaxRings = 6;
    private const int DeferredClearFrames = 4;
    private const double InnerSkirtMeters = 40.0;
    private const double RangeThresholdMeters = 1_000.0;

    private const Mesh.ArrayFormat MorphVertexFormat = (Mesh.ArrayFormat)(
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom0Shift) |
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom1Shift));

    private static readonly Vector3 LodTintColor = new(0.35f, 0.1f, 0.8f);
    private static readonly ParallelOptions BackgroundParallelOptions = new()
    {
        MaxDegreeOfParallelism = Math.Max(1, System.Environment.ProcessorCount / 2),
    };

    private readonly record struct RingSignature(
        int Index,
        double StepMeters,
        double CenterEast,
        double CenterNorth,
        double InnerMinEast,
        double InnerMaxEast,
        double InnerMinNorth,
        double InnerMaxNorth,
        bool HasInnerRect,
        bool HasParent,
        long Generation,
        bool IsGlobe)
    {
        public static RingSignature From(
            TerrainLodMath.ClipmapRing r, bool hasParent, long generation, bool isGlobe) =>
            new(r.Index, r.StepMeters, r.CenterEast, r.CenterNorth,
                r.InnerMinEast, r.InnerMaxEast, r.InnerMinNorth, r.InnerMaxNorth,
                r.HasInnerRect, hasParent, generation, isGlobe);
    }

    private sealed class RingSampleData
    {
        public required TerrainLodMath.ClipmapRing Ring { get; init; }
        public required RingSignature Signature { get; init; }
        public required bool[] QuadEmit { get; init; }
        public required bool[] VertActive { get; init; }
        public required float[] Heights { get; init; }
        public required Vector3[] Normals { get; init; }
        public required bool[] ParentValid { get; init; }
        public required float[] ParentHeights { get; init; }
        public required Vector3[] ParentNormals { get; init; }
        public int ActiveVertexCount { get; set; }
        public int EmittedQuadCount { get; set; }
    }

    private sealed class RingCache
    {
        public long MinGridX;
        public long MinGridY;
        public int Side;
        public float[] Heights = Array.Empty<float>();
        public Vector3[] Normals = Array.Empty<Vector3>();
        public bool[] Valid = Array.Empty<bool>();
        public float[] ParentHeights = Array.Empty<float>();
        public Vector3[] ParentNormals = Array.Empty<Vector3>();
        public bool[] ParentValid = Array.Empty<bool>();
    }

    private sealed class Job
    {
        public required double East { get; init; }
        public required double North { get; init; }
        public required double Outer { get; init; }
        public required int RingCount { get; init; }
        public required long Generation { get; init; }
        public required RingSampleData?[] Rings { get; init; }
        public double SampleMilliseconds { get; set; }
    }

    private readonly record struct JobRequest(
        double East,
        double North,
        double Outer,
        long Generation,
        RingSignature?[] KnownSignatures);

    private sealed class BuiltRingLayout
    {
        public required TerrainLodMath.ClipmapRing Ring { get; init; }
        public required int[] VertexIndexMap { get; init; } // Side*Side -> mesh vertex index or -1
        public required bool[] QuadEmit { get; init; }
        public required double AnchorEast { get; init; }
        public required double AnchorNorth { get; init; }

        public void ReturnPooled()
        {
            ArrayPool<int>.Shared.Return(VertexIndexMap);
            ArrayPool<bool>.Shared.Return(QuadEmit);
        }
    }

    private sealed class LandBufferSet
    {
        public required int VertexCount { get; init; }
        public required int IndexCount { get; init; }
        public required Vector3[] Vertices { get; init; }
        public required Vector3[] Normals { get; init; }
        public required float[] Custom0 { get; init; }
        public required float[] Custom1 { get; init; }
        public required int[] Indices { get; init; }
        public required Vector2[]? GridUv { get; init; }
        public required Vector2[]? GeographicUv { get; init; }
    }

    private sealed class RingBuildResult
    {
        public required int RingIndex { get; init; }
        public required RingSignature Signature { get; init; }
        public required LandBufferSet Land { get; init; }
        public Vector3[]? SeaVertices { get; init; }
        public Vector2[]? SeaUv { get; init; }
        public int[]? SeaIndices { get; init; }
        public required int GlobeBytes { get; init; }
        public required int Vertices { get; init; }
        public required int NonSkirtVertices { get; init; }
        public required int Triangles { get; init; }
        public required BuiltRingLayout Layout { get; init; }
        public required bool HasRockPotential { get; init; }
        public required double AnchorEast { get; init; }
        public required double AnchorNorth { get; init; }
    }

    private sealed class Result
    {
        public required RingBuildResult?[] Rings { get; init; }
        public required int RingCount { get; init; }
        public required double East { get; init; }
        public required double North { get; init; }
        public required double Outer { get; init; }
        public required long Generation { get; init; }
        public required double SampleMilliseconds { get; init; }
        public required double BuildMilliseconds { get; init; }
    }

    private sealed class BuildScratch
    {
        public readonly List<(int A, int B)> SkirtEdges = new(256);
        public readonly Dictionary<int, int> SkirtSourceToIndex = new(256);
        public readonly List<int> SkirtSourceList = new(256);
        public readonly List<double> SeaInnerEast = new(1024);
        public readonly List<double> SeaInnerNorth = new(1024);
        public readonly List<(int A, int B, int C, int D)> SeaInnerQuads = new(1024);
        public readonly List<int> SeaIndices = new(8192);
    }

    private readonly BlockingCollection<JobRequest> _work = new();
    private readonly ConcurrentQueue<Result> _results = new();
    private readonly RingCache?[] _ringCaches = new RingCache?[MaxRings];
    private readonly ConcurrentBag<LandBufferSet>[] _landBufferPools = new ConcurrentBag<LandBufferSet>[MaxRings];
    private readonly BuildScratch _workerScratch = new();
    private readonly BuildScratch _prewarmScratch = new();
    private readonly object _cacheGate = new();
    private long _cacheGeneration;
    private long _workerCacheGeneration;

    private Func<double, double, double> _heightAt = null!;
    internal GlobeRender? Globe { get; init; }
    /// <summary>
    /// Optional round-Earth height source keyed by clipmap ring index (0 = finest 400 m,
    /// 1..2 = h1200, 3 = h300, 4+ = h75) so heights are 100 % world-stationary per ring.
    /// </summary>
    internal Func<double, double, int, double>? GeographicHeightByRing { get; init; }
    internal MeshInstance3D? GlobeSea { get; set; }

    private struct DeferredMeshClear
    {
        public ArrayMesh Mesh;
        public int FramesRemaining;
    }

    private readonly MeshInstance3D?[] _ringNodes = new MeshInstance3D?[MaxRings];
    private readonly ArrayMesh?[,] _ringMeshes = new ArrayMesh?[MaxRings, 2];
    private readonly int[] _ringFrontSlot = new int[MaxRings];
    private readonly MeshInstance3D?[] _seaRingNodes = new MeshInstance3D?[MaxRings];
    private readonly ArrayMesh?[,] _seaRingMeshes = new ArrayMesh?[MaxRings, 2];
    private readonly int[] _seaFrontSlot = new int[MaxRings];
    private readonly List<DeferredMeshClear> _deferredMeshClears = new();
    private readonly RingSignature?[] _builtSignatures = new RingSignature?[MaxRings];
    private readonly BuiltRingLayout?[] _builtLayouts = new BuiltRingLayout?[MaxRings];
    private readonly int[] _ringVertices = new int[MaxRings];
    private readonly int[] _ringNonSkirtVertices = new int[MaxRings];
    private readonly int[] _ringTriangles = new int[MaxRings];
    private readonly int[] _ringGlobeBytes = new int[MaxRings];
    private readonly RingBuildResult?[] _pendingRingResults = new RingBuildResult?[MaxRings];

    private ShaderMaterial _rockMaterial = null!;
    private ShaderMaterial _lowlandMaterial = null!;
    private bool _lodTintEnabled;
    private Thread? _worker;
    private volatile bool _stopping;

    private double _mapHalfExtent;
    private double _focusEast;
    private double _focusNorth;
    private double _outer = 40_000.0;
    private double _builtEast;
    private double _builtNorth;
    private double _builtOuter = double.NaN;
    private long _builtGeneration = -1;
    private int _builtRingCount;
    private bool _hasMesh;
    private volatile bool _workerBusy;
    private bool _ready;

    // Pending job metadata used for [far] logging once the last pending ring of a batch commits.
    private Result? _pendingJobMeta;
    private bool _pendingJobRebuiltAny;

    private int _vertexCount;
    private int _triangleCount;
    private int _globeBytes;
    private int _rebuildCount;
    private double _lastSampleMilliseconds;
    private double _lastBuildMilliseconds;

    public FarTerrainLod()
    {
        for (int k = 0; k < MaxRings; k++)
            _landBufferPools[k] = new ConcurrentBag<LandBufferSet>();
    }

    public static double ClampOuter(double meters) => Math.Clamp(
        meters, MinOuterRadiusMeters, MaxOuterRadiusMeters);

    internal static double ClampOuter(double meters, GlobeRender? globe) =>
        globe?.ShowHorizon == true
            ? Math.Clamp(meters, MinOuterRadiusMeters, HorizonProbeRadiusMeters)
            : ClampOuter(meters);

    public void Build(
        ShaderMaterial material, double mapHalfExtent,
        Func<double, double, double> meshHeightAt,
        ShaderMaterial? lowlandMaterial = null)
    {
        _rockMaterial = material;
        _lowlandMaterial = lowlandMaterial ?? material;
        _mapHalfExtent = mapHalfExtent;
        _heightAt = meshHeightAt;

        // Pre-create ring 0 node so initial scene tree is ready.
        EnsureRingNode(0);

        _worker = new Thread(WorkerLoop)
        {
            IsBackground = true,
            Name = "Far terrain meshing",
        };
        _worker.Start();
        _ready = true;
    }

    private MeshInstance3D EnsureRingNode(int k)
    {
        if (_ringNodes[k] is { } existing)
            return existing;

        var node = new MeshInstance3D
        {
            Name = k == 0 ? "FarTerrain" : $"FarTerrainRing{k}",
            MaterialOverride = _rockMaterial,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 2_048.0f,
            Visible = false,
        };
        if (Globe is null)
            node.SetInstanceShaderParameter("curvature", 1.0f);
        node.SetInstanceShaderParameter("near_cutout", 0.0f);
        if (_lodTintEnabled)
            node.SetInstanceShaderParameter("lod_tint", LodTintColor);
        AddChild(node);
        _ringNodes[k] = node;
        return node;
    }

    private MeshInstance3D? EnsureSeaRingNode(int k)
    {
        if (GlobeSea is null)
            return null;
        if (_seaRingNodes[k] is { } existing)
            return existing;

        var seaNode = new MeshInstance3D
        {
            Name = $"GlobeSeaRing{k}",
            MaterialOverride = GlobeSea.MaterialOverride,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 2_048.0f,
            Visible = false,
        };
        GlobeSea.AddChild(seaNode);
        _seaRingNodes[k] = seaNode;
        return seaNode;
    }

    public override void _ExitTree()
    {
        Shutdown();
    }

    public double OuterRadius => _builtOuter;
    public int VertexCount => _vertexCount;
    public int TriangleCount => _triangleCount;
    public int RebuildCount => _rebuildCount;
    public double LastSampleMilliseconds => _lastSampleMilliseconds;
    public double LastBuildMilliseconds => _lastBuildMilliseconds;

    internal void SetLodTint()
    {
        _lodTintEnabled = true;
        for (int k = 0; k < MaxRings; k++)
            _ringNodes[k]?.SetInstanceShaderParameter("lod_tint", LodTintColor);
    }

    public bool IsPending => _workerBusy || !_results.IsEmpty || HasPendingRingCommits();

    private bool HasPendingRingCommits()
    {
        for (int k = 0; k < MaxRings; k++)
        {
            if (_pendingRingResults[k] is not null)
                return true;
        }
        return false;
    }

    public double ResidentMegabytes =>
        (_vertexCount * (sizeof(float) * 14) + _triangleCount * 3 * sizeof(int) + _globeBytes)
        / (1024.0 * 1024.0);

    public void SetOuterRadius(double meters)
    {
        _outer = ClampOuter(meters, Globe);
    }

    public void SetFocus(double eastMeters, double northMeters)
    {
        _focusEast = eastMeters;
        _focusNorth = northMeters;
    }

    /// <summary>Forces the next update to resample and rebuild (e.g. after patch/tile load).</summary>
    public void Invalidate()
    {
        _builtOuter = double.NaN;
        Interlocked.Increment(ref _cacheGeneration);
    }

    public void Prewarm(double eastMeters, double northMeters, double outerMeters)
    {
        if (!_ready)
            return;

        DrainResults(commitAll: true);
        _focusEast = eastMeters;
        _focusNorth = northMeters;
        _outer = ClampOuter(outerMeters, Globe);

        long prewarmStart = Stopwatch.GetTimestamp();
        long gen = Interlocked.Read(ref _cacheGeneration);
        RingSignature?[] known = SnapshotBuiltSignatures();
        Job job = CreateJob(_focusEast, _focusNorth, _outer, gen, known);
        lock (_cacheGate)
        {
            if (_workerCacheGeneration != gen)
            {
                ClearRingCaches();
                _workerCacheGeneration = gen;
            }

            SampleJobRings(job);
        }

        _lastSampleMilliseconds = ElapsedMilliseconds(prewarmStart);
        job.SampleMilliseconds = _lastSampleMilliseconds;
        Result result = BuildCpuResult(job, _prewarmScratch);
        ApplyResultImmediate(result);
        double totalMs = ElapsedMilliseconds(prewarmStart);
        GD.Print($"[far] prewarm {_vertexCount} vertices, "
                 + $"{_triangleCount} triangles, {job.RingCount} rings, "
                 + $"outer {result.Outer / 1000.0:0} km, "
                 + $"sample {result.SampleMilliseconds:0.0} ms, "
                 + $"mesh {result.BuildMilliseconds:0.0} ms, "
                 + $"{ResidentMegabytes:0.00} MB, total {totalMs:0.0} ms");
    }

    public override void _Process(double delta)
    {
        if (!_ready)
            return;

        ProcessDeferredMeshClears();

        DrainResults(commitAll: false);

        if (!_workerBusy && !HasPendingRingCommits())
            MaybeStart();
    }

    private RingSignature?[] SnapshotBuiltSignatures()
    {
        var copy = new RingSignature?[MaxRings];
        for (int k = 0; k < MaxRings; k++)
            copy[k] = _builtSignatures[k];
        return copy;
    }

    private void MaybeStart()
    {
        double outer = ClampOuter(_outer, Globe);
        int targetRingCount = TerrainLodMath.RingCountForOuter(outer);
        long gen = Interlocked.Read(ref _cacheGeneration);

        bool needsRebuild = !_hasMesh
            || targetRingCount != _builtRingCount
            || gen != _builtGeneration;

        if (!needsRebuild)
        {
            // Check Ring 0 inner cutout (near snap) and every ring's own snap center.
            double nearE = TerrainLodMath.SnapNearCenter(_focusEast);
            double nearN = TerrainLodMath.SnapNearCenter(_focusNorth);
            if (_builtSignatures[0] is not { } sig0
                || Math.Abs((sig0.InnerMinEast + sig0.InnerMaxEast) * 0.5 - nearE) > 1e-3
                || Math.Abs((sig0.InnerMinNorth + sig0.InnerMaxNorth) * 0.5 - nearN) > 1e-3)
            {
                needsRebuild = true;
            }
            else
            {
                for (int k = 0; k < targetRingCount; k++)
                {
                    double step = TerrainLodMath.FarBaseStepMeters * (1 << k);
                    double ce = TerrainLodMath.SnapCenter(_focusEast, step);
                    double cn = TerrainLodMath.SnapCenter(_focusNorth, step);
                    if (_builtSignatures[k] is not { } sigK || sigK.CenterEast != ce || sigK.CenterNorth != cn)
                    {
                        needsRebuild = true;
                        break;
                    }
                }
            }
        }

        if (!needsRebuild)
        {
            if (double.IsNaN(_builtOuter) || Math.Abs(outer - _builtOuter) > RangeThresholdMeters)
            {
                _builtOuter = outer;
                if (GlobeSea?.MaterialOverride is ShaderMaterial seaMaterial)
                    seaMaterial.SetShaderParameter("globe_outer_m", (float)outer);
            }
            return;
        }

        _workerBusy = true;
        try
        {
            _work.Add(new JobRequest(_focusEast, _focusNorth, outer, gen, SnapshotBuiltSignatures()));
        }
        catch (InvalidOperationException)
        {
            _workerBusy = false;
        }
    }

    private void SampleJobRings(Job job)
    {
        for (int r = job.RingCount - 1; r >= 0; r--)
        {
            RingSampleData? ringData = job.Rings[r];
            if (ringData is null)
                continue;

            int side = ringData.Ring.VerticesPerSide;
            Func<double, double, double> ringSampler = GetRingHeightSampler(r);
            Func<double, double, double>? parentSampler = r < job.RingCount - 1
                ? GetRingHeightSampler(r + 1)
                : null;
            RingSampleData? outerData = r < job.RingCount - 1 ? job.Rings[r + 1] : null;
            RingCache? outerCache = (r < job.RingCount - 1 && outerData is null && r + 1 < _ringCaches.Length)
                ? _ringCaches[r + 1]
                : null;
            int ringIdx = r;
            Parallel.For(0, side, BackgroundParallelOptions, row =>
                SampleRow(job, ringIdx, row, ringSampler, parentSampler, outerData, outerCache));
            StoreRingCache(r, ringData);
        }
    }

    private Job CreateJob(
        double east, double north, double outer, long generation, RingSignature?[] knownSignatures)
    {
        TerrainLodMath.ClipmapRing[] ringSpecs = TerrainLodMath.BuildClipmapRings(east, north, outer);
        int ringCount = ringSpecs.Length;
        var rings = new RingSampleData?[ringCount];
        bool isGlobe = Globe is not null;

        for (int k = 0; k < ringCount; k++)
        {
            TerrainLodMath.ClipmapRing r = ringSpecs[k];
            bool hasParent = k < ringCount - 1;
            RingSignature sig = RingSignature.From(r, hasParent, generation, isGlobe);
            if (k < knownSignatures.Length && knownSignatures[k] is { } known && known == sig)
                continue;

            int cells = r.CellsPerSide;
            int side = r.VerticesPerSide;
            int quadLen = cells * cells;
            int vertLen = side * side;
            bool[] quadEmit = ArrayPool<bool>.Shared.Rent(quadLen);
            bool[] vertActive = ArrayPool<bool>.Shared.Rent(vertLen);
            Array.Clear(quadEmit, 0, quadLen);
            Array.Clear(vertActive, 0, vertLen);
            int emitted = 0;

            for (int j = 0; j < cells; j++)
            {
                double n0 = r.MinNorth + j * r.StepMeters;
                double n1 = n0 + r.StepMeters;
                for (int i = 0; i < cells; i++)
                {
                    double e0 = r.MinEast + i * r.StepMeters;
                    double e1 = e0 + r.StepMeters;

                    // Exact integer cutout matching either the near-chunk square (k == 0)
                    // or Ring k-1's outer perimeter (k > 0).
                    double ce = 0.5 * (e0 + e1);
                    double cn = 0.5 * (n0 + n1);
                    bool skip = r.HasInnerRect
                        && ce > r.InnerMinEast && ce < r.InnerMaxEast
                        && cn > r.InnerMinNorth && cn < r.InnerMaxNorth;

                    if (skip)
                        continue;

                    quadEmit[j * cells + i] = true;
                    emitted++;
                    vertActive[j * side + i] = true;
                    vertActive[j * side + i + 1] = true;
                    vertActive[(j + 1) * side + i] = true;
                    vertActive[(j + 1) * side + i + 1] = true;
                }
            }

            int activeCount = 0;
            for (int v = 0; v < vertLen; v++)
            {
                if (vertActive[v]) activeCount++;
            }

            bool[] parentValid = ArrayPool<bool>.Shared.Rent(vertLen);
            Array.Clear(parentValid, 0, vertLen);

            rings[k] = new RingSampleData
            {
                Ring = r,
                Signature = sig,
                QuadEmit = quadEmit,
                VertActive = vertActive,
                Heights = ArrayPool<float>.Shared.Rent(vertLen),
                Normals = ArrayPool<Vector3>.Shared.Rent(vertLen),
                ParentValid = parentValid,
                ParentHeights = ArrayPool<float>.Shared.Rent(vertLen),
                ParentNormals = ArrayPool<Vector3>.Shared.Rent(vertLen),
                ActiveVertexCount = activeCount,
                EmittedQuadCount = emitted,
            };
        }

        return new Job
        {
            East = east,
            North = north,
            Outer = outer,
            RingCount = ringCount,
            Generation = generation,
            Rings = rings,
        };
    }

    private int SampleRow(
        Job job,
        int ringIndex,
        int j,
        Func<double, double, double>? ringSampler = null,
        Func<double, double, double>? parentSampler = null,
        RingSampleData? outerData = null,
        RingCache? outerCache = null)
    {
        RingSampleData data = job.Rings[ringIndex]!;
        TerrainLodMath.ClipmapRing ring = data.Ring;
        int side = ring.VerticesPerSide;
        bool hasParent = ringIndex < job.RingCount - 1;
        RingCache? cache = ringIndex < _ringCaches.Length ? _ringCaches[ringIndex] : null;
        int half = TerrainLodMath.ClipmapHalfCells;
        int dyFromCenter = Math.Abs(j - half);

        double north = ring.MinNorth + j * ring.StepMeters;
        long gy = ring.MinGridY + j;
        int rowOff = j * side;
        int newlySampled = 0;

        ringSampler ??= GetRingHeightSampler(ringIndex);
        parentSampler ??= hasParent ? GetRingHeightSampler(ringIndex + 1) : null;

        long outerOj = -1;
        int outerSide = 0;
        long outerMinGridX = 0;
        if ((j & 1) == 0 && (gy & 1) == 0)
        {
            if (outerData is not null)
            {
                outerSide = outerData.Ring.VerticesPerSide;
                outerMinGridX = outerData.Ring.MinGridX;
                long oj = (gy >> 1) - outerData.Ring.MinGridY;
                if (oj >= 0 && oj < outerSide)
                    outerOj = oj;
            }
            else if (outerCache is not null)
            {
                outerSide = outerCache.Side;
                outerMinGridX = outerCache.MinGridX;
                long oj = (gy >> 1) - outerCache.MinGridY;
                if (oj >= 0 && oj < outerSide)
                    outerOj = oj;
            }
        }

        for (int i = 0; i < side; i++)
        {
            int idx = rowOff + i;
            if (!data.VertActive[idx])
                continue;

            double east = ring.MinEast + i * ring.StepMeters;
            long gx = ring.MinGridX + i;

            bool cacheHit = false;
            int cacheIdx = -1;
            if (cache is not null && cache.Side == side)
            {
                long ci = gx - cache.MinGridX;
                long cj = gy - cache.MinGridY;
                if (ci >= 0 && ci < side && cj >= 0 && cj < side)
                {
                    cacheIdx = (int)(cj * side + ci);
                    if (cache.Valid[cacheIdx])
                    {
                        data.Heights[idx] = cache.Heights[cacheIdx];
                        data.Normals[idx] = cache.Normals[cacheIdx];
                        cacheHit = true;
                    }
                }
            }

            if (!cacheHit)
            {
                double h = TerrainLodMath.SampleCrestAndNormal(
                    ringSampler, east, north, ring.StepMeters, out Vec3 nEnu);
                data.Heights[idx] = (float)h;
                data.Normals[idx] = new Vector3((float)nEnu.X, (float)nEnu.Z, (float)-nEnu.Y).Normalized();
                newlySampled++;
            }

            // Sample parent coarse level ONLY on even-even vertices in/near the morph band.
            if (hasParent && (i & 1) == 0 && (j & 1) == 0)
            {
                int boxSteps = Math.Max(Math.Abs(i - half), dyFromCenter);
                if (boxSteps >= TerrainLodMath.ParentSampleMinSteps)
                {
                    if (cache is not null && cacheIdx >= 0 && cache.ParentValid[cacheIdx])
                    {
                        data.ParentHeights[idx] = cache.ParentHeights[cacheIdx];
                        data.ParentNormals[idx] = cache.ParentNormals[cacheIdx];
                        data.ParentValid[idx] = true;
                    }
                    else if (outerOj >= 0)
                    {
                        long oi = (gx >> 1) - outerMinGridX;
                        if (oi >= 0 && oi < outerSide)
                        {
                            int oIdx = (int)(outerOj * outerSide + oi);
                            if (outerData is not null && outerData.VertActive[oIdx])
                            {
                                data.ParentHeights[idx] = outerData.Heights[oIdx];
                                data.ParentNormals[idx] = outerData.Normals[oIdx];
                                data.ParentValid[idx] = true;
                                continue;
                            }
                            if (outerCache is not null && outerCache.Valid[oIdx])
                            {
                                data.ParentHeights[idx] = outerCache.Heights[oIdx];
                                data.ParentNormals[idx] = outerCache.Normals[oIdx];
                                data.ParentValid[idx] = true;
                                continue;
                            }
                        }
                        double ph = TerrainLodMath.SampleCrestAndNormal(
                            parentSampler!, east, north, ring.StepMeters * 2.0, out Vec3 pnEnu);
                        data.ParentHeights[idx] = (float)ph;
                        data.ParentNormals[idx] = new Vector3((float)pnEnu.X, (float)pnEnu.Z, (float)-pnEnu.Y).Normalized();
                        data.ParentValid[idx] = true;
                        newlySampled++;
                    }
                    else
                    {
                        double ph = TerrainLodMath.SampleCrestAndNormal(
                            parentSampler!, east, north, ring.StepMeters * 2.0, out Vec3 pnEnu);
                        data.ParentHeights[idx] = (float)ph;
                        data.ParentNormals[idx] = new Vector3((float)pnEnu.X, (float)pnEnu.Z, (float)-pnEnu.Y).Normalized();
                        data.ParentValid[idx] = true;
                        newlySampled++;
                    }
                }
            }
        }

        return newlySampled;
    }

    private Func<double, double, double> GetRingHeightSampler(int ringIndex)
    {
        if (GeographicHeightByRing is { } geo)
            return (e, n) => geo(e, n, ringIndex);
        return (e, n) => Math.Abs(e) > _mapHalfExtent || Math.Abs(n) > _mapHalfExtent
            ? -10.0
            : _heightAt(e, n);
    }

    private void StoreRingCache(int ringIndex, RingSampleData data)
    {
        if (ringIndex >= _ringCaches.Length)
            return;

        if (_ringCaches[ringIndex] is { } oldCache)
            ReturnCacheArrays(oldCache);

        _ringCaches[ringIndex] = new RingCache
        {
            MinGridX = data.Ring.MinGridX,
            MinGridY = data.Ring.MinGridY,
            Side = data.Ring.VerticesPerSide,
            Heights = data.Heights,
            Normals = data.Normals,
            Valid = data.VertActive,
            ParentHeights = data.ParentHeights,
            ParentNormals = data.ParentNormals,
            ParentValid = data.ParentValid,
        };
    }

    private void ClearRingCaches()
    {
        for (int i = 0; i < _ringCaches.Length; i++)
        {
            if (_ringCaches[i] is { } oldCache)
            {
                ReturnCacheArrays(oldCache);
                _ringCaches[i] = null;
            }
        }
    }

    private static void ReturnCacheArrays(RingCache cache)
    {
        if (cache.Heights.Length > 0) ArrayPool<float>.Shared.Return(cache.Heights);
        if (cache.Normals.Length > 0) ArrayPool<Vector3>.Shared.Return(cache.Normals);
        if (cache.Valid.Length > 0) ArrayPool<bool>.Shared.Return(cache.Valid);
        if (cache.ParentHeights.Length > 0) ArrayPool<float>.Shared.Return(cache.ParentHeights);
        if (cache.ParentNormals.Length > 0) ArrayPool<Vector3>.Shared.Return(cache.ParentNormals);
        if (cache.ParentValid.Length > 0) ArrayPool<bool>.Shared.Return(cache.ParentValid);
    }

    private void DrainResults(bool commitAll)
    {
        bool hasQueue = !_results.IsEmpty;
        bool hasPending = HasPendingRingCommits();
        if (!hasQueue && !hasPending)
            return;

        long start = Stopwatch.GetTimestamp();
        long activeGen = Interlocked.Read(ref _cacheGeneration);

        while (_results.TryDequeue(out Result? result))
        {
            _workerBusy = false;
            if (result.Generation != activeGen)
            {
                DiscardResult(result);
                continue;
            }

            bool anyBuilt = false;
            for (int k = 0; k < result.Rings.Length; k++)
            {
                if (result.Rings[k] is { } ringRes)
                {
                    if (_pendingRingResults[k] is { } oldPending)
                        RecycleRingBuildResult(oldPending);
                    _pendingRingResults[k] = ringRes;
                    anyBuilt = true;
                }
            }

            // Hide rings beyond the new ringCount immediately if shrinking.
            HideUnusedRings(result.RingCount);

            _pendingJobMeta = result;
            _pendingJobRebuiltAny = anyBuilt;
        }

        // Drop any pending commits invalidated before they landed.
        for (int k = 0; k < MaxRings; k++)
        {
            if (_pendingRingResults[k] is { } pending && pending.Signature.Generation != activeGen)
            {
                RecycleRingBuildResult(pending);
                _pendingRingResults[k] = null;
            }
        }

        if (commitAll)
        {
            FlushDeferredMeshClears();
            for (int k = 0; k < MaxRings; k++)
            {
                if (_pendingRingResults[k] is { } ringRes)
                {
                    _pendingRingResults[k] = null;
                    CommitRing(ringRes, deferClear: false);
                }
            }
        }
        else
        {
            // Commit at most 1 ring upload per frame (inner-most first).
            for (int k = 0; k < MaxRings; k++)
            {
                if (_pendingRingResults[k] is { } ringRes)
                {
                    _pendingRingResults[k] = null;
                    CommitRing(ringRes, deferClear: true);
                    break;
                }
            }
        }

        if (!HasPendingRingCommits() && _pendingJobMeta is { } meta)
        {
            FinalizeBatchMetadata(meta, _pendingJobRebuiltAny);
            _pendingJobMeta = null;
            _pendingJobRebuiltAny = false;
        }

        double elapsed = ElapsedMilliseconds(start);
        StreamBudget.Consume(elapsed);
        PerfTrace.AddFar(elapsed);
    }

    private void ApplyResultImmediate(Result result)
    {
        FlushDeferredMeshClears();
        HideUnusedRings(result.RingCount);
        bool anyBuilt = false;
        for (int k = 0; k < result.Rings.Length; k++)
        {
            if (result.Rings[k] is { } ringRes)
            {
                CommitRing(ringRes, deferClear: false);
                anyBuilt = true;
            }
        }
        FinalizeBatchMetadata(result, anyBuilt);
    }

    private void HideUnusedRings(int activeRingCount)
    {
        for (int k = activeRingCount; k < MaxRings; k++)
        {
            if (_pendingRingResults[k] is { } pending)
            {
                RecycleRingBuildResult(pending);
                _pendingRingResults[k] = null;
            }
            if (_ringNodes[k] is { } node)
                node.Visible = false;
            if (_seaRingNodes[k] is { } seaNode)
                seaNode.Visible = false;
            _builtSignatures[k] = null;
            if (_builtLayouts[k] is { } oldLayout)
            {
                oldLayout.ReturnPooled();
                _builtLayouts[k] = null;
            }
            _ringVertices[k] = 0;
            _ringNonSkirtVertices[k] = 0;
            _ringTriangles[k] = 0;
            _ringGlobeBytes[k] = 0;
        }
        _builtRingCount = activeRingCount;
        RecomputeResidentTotals();
    }

    private void ProcessDeferredMeshClears()
    {
        for (int i = _deferredMeshClears.Count - 1; i >= 0; i--)
        {
            DeferredMeshClear entry = _deferredMeshClears[i];
            entry.FramesRemaining--;
            if (entry.FramesRemaining <= 0)
            {
                if (entry.Mesh.GetSurfaceCount() > 0)
                    entry.Mesh.ClearSurfaces();
                _deferredMeshClears.RemoveAt(i);
            }
            else
            {
                _deferredMeshClears[i] = entry;
            }
        }
    }

    private void ScheduleOrClearMesh(ArrayMesh mesh, bool deferClear)
    {
        if (mesh.GetSurfaceCount() == 0)
            return;

        if (!deferClear)
        {
            mesh.ClearSurfaces();
            return;
        }

        for (int i = 0; i < _deferredMeshClears.Count; i++)
        {
            if (ReferenceEquals(_deferredMeshClears[i].Mesh, mesh))
            {
                _deferredMeshClears[i] = new DeferredMeshClear
                {
                    Mesh = mesh,
                    FramesRemaining = DeferredClearFrames,
                };
                return;
            }
        }

        _deferredMeshClears.Add(new DeferredMeshClear
        {
            Mesh = mesh,
            FramesRemaining = DeferredClearFrames,
        });
    }

    private void RemoveDeferredClear(ArrayMesh mesh)
    {
        for (int i = _deferredMeshClears.Count - 1; i >= 0; i--)
        {
            if (ReferenceEquals(_deferredMeshClears[i].Mesh, mesh))
                _deferredMeshClears.RemoveAt(i);
        }
    }

    private void FlushDeferredMeshClears()
    {
        for (int i = 0; i < _deferredMeshClears.Count; i++)
        {
            ArrayMesh mesh = _deferredMeshClears[i].Mesh;
            if (mesh.GetSurfaceCount() > 0)
                mesh.ClearSurfaces();
        }
        _deferredMeshClears.Clear();
    }

    private void CommitRing(RingBuildResult ringRes, bool deferClear)
    {
        int k = ringRes.RingIndex;
        long commitStart = Stopwatch.GetTimestamp();

        MeshInstance3D node = EnsureRingNode(k);
        int prevFrontSlot = _ringFrontSlot[k];
        ArrayMesh? prevFrontMesh = _ringMeshes[k, prevFrontSlot];
        int backSlot = 1 - prevFrontSlot;
        ArrayMesh mesh = _ringMeshes[k, backSlot] ??= new ArrayMesh();
        RemoveDeferredClear(mesh);
        if (mesh.GetSurfaceCount() > 0)
            mesh.ClearSurfaces();

        using (var arrays = new Godot.Collections.Array())
        {
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = ringRes.Land.Vertices;
            arrays[(int)Mesh.ArrayType.Normal] = ringRes.Land.Normals;
            arrays[(int)Mesh.ArrayType.Custom0] = ringRes.Land.Custom0;
            arrays[(int)Mesh.ArrayType.Custom1] = ringRes.Land.Custom1;
            arrays[(int)Mesh.ArrayType.Index] = ringRes.Land.Indices;
            if (ringRes.Land.GridUv is not null)
                arrays[(int)Mesh.ArrayType.TexUV] = ringRes.Land.GridUv;
            if (ringRes.Land.GeographicUv is not null)
                arrays[(int)Mesh.ArrayType.TexUV2] = ringRes.Land.GeographicUv;

            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, flags: MorphVertexFormat);
        }

        if (node.Mesh != mesh)
            node.Mesh = mesh;
        _ringFrontSlot[k] = backSlot;
        if (prevFrontMesh is not null && !ReferenceEquals(prevFrontMesh, mesh) && prevFrontMesh.GetSurfaceCount() > 0)
            ScheduleOrClearMesh(prevFrontMesh, deferClear);
        node.MaterialOverride = ringRes.HasRockPotential ? _rockMaterial : _lowlandMaterial;
        node.SetInstanceShaderParameter("rock_chunk_enable", ringRes.HasRockPotential ? 1.0f : 0.0f);
        node.Visible = true;
        Globe?.Place(node, ringRes.AnchorEast, ringRes.AnchorNorth, gridUv: true, exactMesh: true);

        double landUploadMs = ElapsedMilliseconds(commitStart);
        long seaStart = Stopwatch.GetTimestamp();

        if (Globe is not null && GlobeSea is not null)
        {
            int prevSeaSlot = _seaFrontSlot[k];
            ArrayMesh? prevSeaMesh = _seaRingMeshes[k, prevSeaSlot];
            if (ringRes.SeaIndices is { Length: > 0 } seaIndices
                && ringRes.SeaVertices is { } seaVertices
                && ringRes.SeaUv is { } seaUv)
            {
                MeshInstance3D seaNode = EnsureSeaRingNode(k)!;
                int backSeaSlot = 1 - prevSeaSlot;
                ArrayMesh seaMesh = _seaRingMeshes[k, backSeaSlot] ??= new ArrayMesh();
                RemoveDeferredClear(seaMesh);
                if (seaMesh.GetSurfaceCount() > 0)
                    seaMesh.ClearSurfaces();
                using (var seaArrays = new Godot.Collections.Array())
                {
                    seaArrays.Resize((int)Mesh.ArrayType.Max);
                    seaArrays[(int)Mesh.ArrayType.Vertex] = seaVertices;
                    seaArrays[(int)Mesh.ArrayType.TexUV] = seaUv;
                    seaArrays[(int)Mesh.ArrayType.Index] = seaIndices;
                    seaMesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, seaArrays);
                }

                if (seaNode.Mesh != seaMesh)
                    seaNode.Mesh = seaMesh;
                _seaFrontSlot[k] = backSeaSlot;
                if (prevSeaMesh is not null && !ReferenceEquals(prevSeaMesh, seaMesh) && prevSeaMesh.GetSurfaceCount() > 0)
                    ScheduleOrClearMesh(prevSeaMesh, deferClear);
                seaNode.MaterialOverride = GlobeSea.MaterialOverride;
                seaNode.Visible = true;
                Globe.Place(seaNode, ringRes.AnchorEast, ringRes.AnchorNorth, gridUv: true, exactMesh: true);
            }
            else if (_seaRingNodes[k] is { } existingSea)
            {
                existingSea.Visible = false;
                existingSea.Mesh = null;
                _seaFrontSlot[k] = 1 - prevSeaSlot;
                if (prevSeaMesh is not null && prevSeaMesh.GetSurfaceCount() > 0)
                    ScheduleOrClearMesh(prevSeaMesh, deferClear);
            }
        }

        double seaUploadMs = ElapsedMilliseconds(seaStart);
        if (PerfTrace.GlobeStages)
            GD.Print(FormattableString.Invariant(
                $"[globe-stages] far ring={k} land_upload={landUploadMs:F3} sea_upload={seaUploadMs:F3} ms verts={ringRes.Vertices}"));

        if (_builtLayouts[k] is { } oldLayout)
            oldLayout.ReturnPooled();
        _builtLayouts[k] = ringRes.Layout;
        _builtSignatures[k] = ringRes.Signature;
        _ringVertices[k] = ringRes.Vertices;
        _ringNonSkirtVertices[k] = ringRes.NonSkirtVertices;
        _ringTriangles[k] = ringRes.Triangles;
        _ringGlobeBytes[k] = ringRes.GlobeBytes;

        // Return exact-sized land CPU arrays back to the ring's buffer pool.
        _landBufferPools[k].Add(ringRes.Land);

        RecomputeResidentTotals();
    }

    private void FinalizeBatchMetadata(Result result, bool anyRebuilt)
    {
        _builtEast = result.East;
        _builtNorth = result.North;
        _builtRingCount = result.RingCount;
        _builtGeneration = result.Generation;
        if (result.Generation == Interlocked.Read(ref _cacheGeneration))
        {
            _builtOuter = result.Outer;
            if (GlobeSea?.MaterialOverride is ShaderMaterial seaMaterial)
                seaMaterial.SetShaderParameter("globe_outer_m", (float)result.Outer);
        }
        _hasMesh = true;
        _lastSampleMilliseconds = result.SampleMilliseconds;
        _lastBuildMilliseconds = result.BuildMilliseconds;
        RecomputeResidentTotals();

        if (anyRebuilt)
        {
            _rebuildCount++;
            if (_rebuildCount <= 2 || _rebuildCount % 10 == 0)
            {
                GD.Print($"[far] {_vertexCount} vertices, {_triangleCount} triangles, "
                         + $"outer {result.Outer / 1000.0:0} km, "
                         + $"sample {result.SampleMilliseconds:0.0} ms, "
                         + $"mesh {result.BuildMilliseconds:0.0} ms, "
                         + $"{ResidentMegabytes:0.00} MB, rebuild {_rebuildCount}");
            }
        }
    }

    private void RecomputeResidentTotals()
    {
        int verts = 0, tris = 0, bytes = 0;
        for (int k = 0; k < _builtRingCount; k++)
        {
            verts += _ringVertices[k];
            tris += _ringTriangles[k];
            bytes += _ringGlobeBytes[k];
        }
        _vertexCount = verts;
        _triangleCount = tris;
        _globeBytes = bytes;
    }

    private void DiscardResult(Result result)
    {
        for (int k = 0; k < result.Rings.Length; k++)
        {
            if (result.Rings[k] is { } ringRes)
                RecycleRingBuildResult(ringRes);
        }
    }

    private void RecycleRingBuildResult(RingBuildResult ringRes)
    {
        ringRes.Layout.ReturnPooled();
        _landBufferPools[ringRes.RingIndex].Add(ringRes.Land);
    }

    internal bool ReportGlobeOverlap(Func<double, double, float?> nearHeight)
    {
        if (Globe is null || _builtRingCount <= 0 || GlobeSea is null)
            throw new InvalidOperationException("Globe overlap requires prewarmed land and sea meshes.");

        double nearMinE = TerrainLodMath.SnapNearCenter(_builtEast) - TerrainLodMath.NearHalfMeters + 50.0;
        double nearMaxE = TerrainLodMath.SnapNearCenter(_builtEast) + TerrainLodMath.NearHalfMeters - 50.0;
        double nearMinN = TerrainLodMath.SnapNearCenter(_builtNorth) - TerrainLodMath.NearHalfMeters + 50.0;
        double nearMaxN = TerrainLodMath.SnapNearCenter(_builtNorth) + TerrainLodMath.NearHalfMeters - 50.0;

        int matched = 0;
        int totalSeaSamples = 0;
        double max = 0, sum = 0, highest = double.NegativeInfinity;
        int count = 0, expected = 0;

        for (int k = 0; k < _builtRingCount; k++)
        {
            ArrayMesh? mesh = _ringMeshes[k, _ringFrontSlot[k]];
            if (mesh is null || mesh.GetSurfaceCount() == 0 || _ringNodes[k] is null || _builtLayouts[k] is not { } layout)
                throw new InvalidOperationException($"Globe overlap requires prewarmed land mesh for ring {k}.");

            using var landArrays = mesh.SurfaceGetArrays(0);
            var grid = landArrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
            var land = landArrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            int nonSkirt = _ringNonSkirtVertices[k];

            if (_seaRingNodes[k]?.Visible == true
                && _seaRingMeshes[k, _seaFrontSlot[k]] is { } sea
                && sea.GetSurfaceCount() > 0)
            {
                using var seaArrays = sea.SurfaceGetArrays(0);
                var seaGrid = seaArrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
                int ringOffset = seaGrid.Length - nonSkirt;
                totalSeaSamples += nonSkirt;
                for (int i = 0; i < nonSkirt; i++)
                {
                    if (grid[i] == seaGrid[ringOffset + i])
                        matched++;
                }
            }

            Transform3D ringTransform = _ringNodes[k]!.GlobalTransform;
            for (int i = 0; i < nonSkirt; i += 4)
            {
                double ve = layout.AnchorEast + grid[i].X;
                double vn = layout.AnchorNorth - grid[i].Y;
                if (ve < nearMinE || ve > nearMaxE || vn < nearMinN || vn > nearMaxN)
                    continue;
                expected++;
                if (nearHeight(ve, vn) is not float y)
                    continue;
                float separation = (ringTransform * land[i]).Y - y;
                max = Math.Max(max, Math.Abs(separation));
                sum += Math.Abs(separation);
                highest = Math.Max(highest, separation);
                count++;
            }
        }

        GD.Print(FormattableString.Invariant(
            $"[globe-terrain-check] far land/sea shared grid samples={matched}/{totalSeaSamples}; near/far overlap absolute max/mean={max * 1000:F3}/{sum / Math.Max(1, count) * 1000:F3}mm maxSigned={highest * 1000:F3}mm (n={count}/{expected})"));
        return matched == totalSeaSamples && count == expected && count > 0;
    }

    private void WorkerLoop()
    {
        while (!_stopping)
        {
            JobRequest request;
            try
            {
                request = _work.Take();
            }
            catch (ObjectDisposedException)
            {
                break;
            }
            catch (InvalidOperationException)
            {
                break;
            }

            try
            {
                Job job = CreateJob(
                    request.East, request.North, request.Outer, request.Generation, request.KnownSignatures);
                long sampleStart = Stopwatch.GetTimestamp();
                lock (_cacheGate)
                {
                    if (_workerCacheGeneration != request.Generation)
                    {
                        ClearRingCaches();
                        _workerCacheGeneration = request.Generation;
                    }

                    SampleJobRings(job);
                }

                job.SampleMilliseconds = ElapsedMilliseconds(sampleStart);
                _results.Enqueue(BuildCpuResult(job, _workerScratch));
            }
            catch (Exception error)
            {
                _workerBusy = false;
                GD.PushError($"Far terrain mesh build failed: {error}");
            }
        }
    }

    private Result BuildCpuResult(Job job, BuildScratch scratch)
    {
        long start = Stopwatch.GetTimestamp();
        int ringCount = job.RingCount;
        var ringResults = new RingBuildResult?[ringCount];
        double totalGeoMs = 0.0;
        double totalProjMs = 0.0;
        int rebuiltCount = 0;

        for (int k = 0; k < ringCount; k++)
        {
            if (job.Rings[k] is not { } data)
                continue;

            ringResults[k] = BuildRingCpu(
                job, k, data, scratch, out double geoMs, out double projMs);
            totalGeoMs += geoMs;
            totalProjMs += projMs;
            rebuiltCount++;
        }

        double buildMs = ElapsedMilliseconds(start);
        if (PerfTrace.GlobeStages && rebuiltCount > 0)
            GD.Print(FormattableString.Invariant(
                $"[globe-stages] far worker rings={rebuiltCount}/{ringCount} geometry={totalGeoMs:F3} projection={totalProjMs:F3} total={buildMs:F3} ms"));

        return new Result
        {
            Rings = ringResults,
            RingCount = ringCount,
            East = job.East,
            North = job.North,
            Outer = job.Outer,
            Generation = job.Generation,
            SampleMilliseconds = job.SampleMilliseconds,
            BuildMilliseconds = buildMs,
        };
    }

    private LandBufferSet RentLandBuffers(
        int ringIndex, int vertexCount, int indexCount, bool needGridUv, bool needGeoUv)
    {
        while (_landBufferPools[ringIndex].TryTake(out LandBufferSet? buf))
        {
            if (buf.VertexCount == vertexCount
                && buf.IndexCount == indexCount
                && (buf.GridUv is not null) == needGridUv
                && (buf.GeographicUv is not null) == needGeoUv)
            {
                return buf;
            }
        }

        return new LandBufferSet
        {
            VertexCount = vertexCount,
            IndexCount = indexCount,
            Vertices = new Vector3[vertexCount],
            Normals = new Vector3[vertexCount],
            Custom0 = new float[vertexCount * 4],
            Custom1 = new float[vertexCount * 4],
            Indices = new int[indexCount],
            GridUv = needGridUv ? new Vector2[vertexCount] : null,
            GeographicUv = needGeoUv ? new Vector2[vertexCount] : null,
        };
    }

    private RingBuildResult BuildRingCpu(
        Job job,
        int ringIndex,
        RingSampleData data,
        BuildScratch scratch,
        out double geometryMs,
        out double projectionMs)
    {
        long ringStart = Stopwatch.GetTimestamp();
        TerrainLodMath.ClipmapRing ring = data.Ring;
        int cells = ring.CellsPerSide;
        int side = ring.VerticesPerSide;
        int gridLen = side * side;
        bool ringHasParent = ringIndex < job.RingCount - 1;

        int[] map = ArrayPool<int>.Shared.Rent(gridLen);
        Array.Fill(map, -1, 0, gridLen);

        int nonSkirtCount = 0;
        for (int v = 0; v < gridLen; v++)
        {
            if (data.VertActive[v])
                map[v] = nonSkirtCount++;
        }

        scratch.SkirtEdges.Clear();
        scratch.SkirtSourceToIndex.Clear();
        scratch.SkirtSourceList.Clear();

        if (ringIndex == 0)
        {
            CollectRing0InnerBoundaryEdges(data, map, scratch.SkirtEdges);
            foreach ((int a, int b) in scratch.SkirtEdges)
            {
                if (!scratch.SkirtSourceToIndex.ContainsKey(a))
                {
                    scratch.SkirtSourceToIndex[a] = nonSkirtCount + scratch.SkirtSourceList.Count;
                    scratch.SkirtSourceList.Add(a);
                }
                if (!scratch.SkirtSourceToIndex.ContainsKey(b))
                {
                    scratch.SkirtSourceToIndex[b] = nonSkirtCount + scratch.SkirtSourceList.Count;
                    scratch.SkirtSourceList.Add(b);
                }
            }
        }

        int vertexCount = nonSkirtCount + scratch.SkirtSourceList.Count;
        int indexCount = (data.EmittedQuadCount + scratch.SkirtEdges.Count) * 6;
        bool isGlobe = Globe is not null;
        bool wantGeoUv = isGlobe && GeographicHeightByRing is not null;

        LandBufferSet landBuf = RentLandBuffers(ringIndex, vertexCount, indexCount, isGlobe, wantGeoUv);
        Vector3[] vertices = landBuf.Vertices;
        Vector3[] normals = landBuf.Normals;
        float[] custom0 = landBuf.Custom0;
        float[] custom1 = landBuf.Custom1;
        int[] indices = landBuf.Indices;
        Vector2[]? gridUv = landBuf.GridUv;
        Vector2[]? geographicUv = landBuf.GeographicUv;

        double[] vertEast = ArrayPool<double>.Shared.Rent(nonSkirtCount);
        double[] vertNorth = ArrayPool<double>.Shared.Rent(nonSkirtCount);
        float[] fineHeights = ArrayPool<float>.Shared.Rent(nonSkirtCount);
        float[] coarseHeights = ArrayPool<float>.Shared.Rent(nonSkirtCount);
        Vector3[] coarseNormals = ArrayPool<Vector3>.Shared.Rent(nonSkirtCount);
        bool[] hasMorph = ArrayPool<bool>.Shared.Rent(nonSkirtCount);
        float[] morphStarts = ArrayPool<float>.Shared.Rent(nonSkirtCount);
        float[] morphEnds = ArrayPool<float>.Shared.Rent(nonSkirtCount);

        GlobeGeodesy.Frame[]? landFrames = null;
        Vector3[]? projectedCoarsePos = null;
        Vector3[]? projectedCoarseNrm = null;
        int[]? seaInnerMap = null;

        try
        {
            int half = TerrainLodMath.ClipmapHalfCells;
            float mStart = (float)ring.MorphStartMeters;
            float mEnd = (float)ring.MorphEndMeters;
            bool hasRockPotential = false;

            for (int j = 0; j < side; j++)
            {
                double north = ring.MinNorth + j * ring.StepMeters;
                for (int i = 0; i < side; i++)
                {
                    int gIdx = j * side + i;
                    int vIdx = map[gIdx];
                    if (vIdx < 0)
                        continue;

                    double east = ring.MinEast + i * ring.StepMeters;
                    // Near LOD 3 is already 100 % morphed to exact 400 m everywhere it overlaps
                    // Far Ring 0 (>= 7.4 km) and sits +ChunkLiftMeters (+0.35 m) above it, so
                    // Far Ring 0 needs zero downward bias (zero cliff at 10 km, zero poke-through).
                    float fh = data.Heights[gIdx];
                    Vector3 fn = data.Normals[gIdx];
                    if (!hasRockPotential && (fh >= 350.0f || fn.Y <= 0.945f))
                        hasRockPotential = true;
                    float ch = fh;
                    Vector3 cn = fn;

                    bool inMorphZone = ringHasParent
                        && Math.Max(Math.Abs(i - half), Math.Abs(j - half)) >= TerrainLodMath.ParentSampleMinSteps;
                    if (inMorphZone)
                    {
                        InterpolateParent(data, i, j, side, out float ph, out Vector3 pn);
                        ch = ph;
                        cn = pn;
                    }

                    vertEast[vIdx] = east;
                    vertNorth[vIdx] = north;
                    fineHeights[vIdx] = fh;
                    coarseHeights[vIdx] = ch;
                    coarseNormals[vIdx] = cn;
                    hasMorph[vIdx] = inMorphZone;
                    morphStarts[vIdx] = inMorphZone ? -mStart : 0.0f;
                    morphEnds[vIdx] = inMorphZone ? mEnd : 0.0f;

                    vertices[vIdx] = new Vector3((float)east, fh, (float)-north);
                    normals[vIdx] = fn;
                    int c4 = vIdx * 4;
                    custom0[c4] = 0.0f;
                    custom0[c4 + 1] = ch - fh;
                    custom0[c4 + 2] = 0.0f;
                    custom0[c4 + 3] = morphStarts[vIdx];
                    custom1[c4] = cn.X - fn.X;
                    custom1[c4 + 1] = cn.Y - fn.Y;
                    custom1[c4 + 2] = cn.Z - fn.Z;
                    custom1[c4 + 3] = morphEnds[vIdx];
                }
            }

            int idxCursor = 0;
            for (int j = 0; j < cells; j++)
            {
                for (int i = 0; i < cells; i++)
                {
                    if (!data.QuadEmit[j * cells + i])
                        continue;
                    int a = map[j * side + i];
                    int b = map[j * side + i + 1];
                    int c = map[(j + 1) * side + i];
                    int d = map[(j + 1) * side + i + 1];

                    // Clockwise from above, matching TerrainWorld.BuildGridMesh (diagonal b-c).
                    indices[idxCursor++] = a;
                    indices[idxCursor++] = c;
                    indices[idxCursor++] = b;
                    indices[idxCursor++] = b;
                    indices[idxCursor++] = c;
                    indices[idxCursor++] = d;
                }
            }

            // Populate Ring 0 inner downward skirt vertices and quads.
            for (int s = 0; s < scratch.SkirtSourceList.Count; s++)
            {
                int src = scratch.SkirtSourceList[s];
                int dst = nonSkirtCount + s;
                Vector3 v = vertices[src];
                vertices[dst] = new Vector3(v.X, v.Y - (float)InnerSkirtMeters, v.Z);
                normals[dst] = normals[src];
                int dst4 = dst * 4;
                custom0[dst4] = 0.0f;
                custom0[dst4 + 1] = 0.0f;
                custom0[dst4 + 2] = 0.0f;
                custom0[dst4 + 3] = 0.0f;
                custom1[dst4] = 0.0f;
                custom1[dst4 + 1] = 0.0f;
                custom1[dst4 + 2] = 0.0f;
                custom1[dst4 + 3] = 0.0f;
            }

            foreach ((int a, int b) in scratch.SkirtEdges)
            {
                int sa = scratch.SkirtSourceToIndex[a];
                int sb = scratch.SkirtSourceToIndex[b];
                indices[idxCursor++] = a;
                indices[idxCursor++] = b;
                indices[idxCursor++] = sa;
                indices[idxCursor++] = b;
                indices[idxCursor++] = sb;
                indices[idxCursor++] = sa;
            }

            double baseGeoMs = ElapsedMilliseconds(ringStart);
            projectionMs = 0.0;
            double globeGeoMs = 0.0;
            int globeBytes = 0;
            double anchorEast = ring.CenterEast;
            double anchorNorth = ring.CenterNorth;
            Vector3[]? seaVertices = null;
            Vector2[]? seaUv = null;
            int[]? seaIndices = null;

            if (Globe is { } globe)
            {
                long projStart = Stopwatch.GetTimestamp();
                GlobeGeodesy.Frame frame = globe.UnitAt(anchorEast, anchorNorth).Basis;

                landFrames = ArrayPool<GlobeGeodesy.Frame>.Shared.Rent(nonSkirtCount);
                projectedCoarsePos = ArrayPool<Vector3>.Shared.Rent(nonSkirtCount);
                projectedCoarseNrm = ArrayPool<Vector3>.Shared.Rent(nonSkirtCount);

                Parallel.For(0, nonSkirtCount, BackgroundParallelOptions, idx =>
                {
                    double e = vertEast[idx], n = vertNorth[idx];
                    Vector2 lonLat = default;
                    GlobeGeodesy.Frame surface = geographicUv is null
                        ? globe.SurfaceAt(e, n)
                        : globe.SurfaceAt(e, n, out lonLat);
                    Vec3 origin = frame.ToLocal(surface.Origin);
                    Vec3 up = frame.ToLocalVector(surface.Up);
                    gridUv![idx] = new Vector2((float)(e - anchorEast), (float)(anchorNorth - n));
                    landFrames[idx] = new GlobeGeodesy.Frame(
                        origin, frame.ToLocalVector(surface.East), frame.ToLocalVector(surface.North), up);
                    if (geographicUv is not null)
                        geographicUv[idx] = lonLat;
                });

                // Build sea triangle indices for this ring (plus Ring 0's inner sea fill).
                const float inlandSeaCullMeters = 25.0f;
                scratch.SeaInnerEast.Clear();
                scratch.SeaInnerNorth.Clear();
                scratch.SeaInnerQuads.Clear();
                scratch.SeaIndices.Clear();

                int seaInnerCount = 0;
                if (ringIndex == 0)
                {
                    seaInnerMap = ArrayPool<int>.Shared.Rent(gridLen);
                    Array.Fill(seaInnerMap, -1, 0, gridLen);

                    void EnsureSeaInnerVertex(int gIdx, int ci, int cj)
                    {
                        if (map[gIdx] >= 0 || seaInnerMap[gIdx] >= 0)
                            return;
                        seaInnerMap[gIdx] = scratch.SeaInnerEast.Count;
                        scratch.SeaInnerEast.Add(ring.MinEast + ci * ring.StepMeters);
                        scratch.SeaInnerNorth.Add(ring.MinNorth + cj * ring.StepMeters);
                    }

                    for (int j = 0; j < cells; j++)
                    {
                        for (int i = 0; i < cells; i++)
                        {
                            if (data.QuadEmit[j * cells + i])
                                continue;
                            int c00 = j * side + i;
                            int c10 = c00 + 1;
                            int c01 = c00 + side;
                            int c11 = c01 + 1;
                            EnsureSeaInnerVertex(c00, i, j);
                            EnsureSeaInnerVertex(c10, i + 1, j);
                            EnsureSeaInnerVertex(c01, i, j + 1);
                            EnsureSeaInnerVertex(c11, i + 1, j + 1);
                            scratch.SeaInnerQuads.Add((c00, c10, c01, c11));
                        }
                    }

                    seaInnerCount = scratch.SeaInnerEast.Count;
                    int ResolveSeaInner(int gIdx) =>
                        map[gIdx] >= 0 ? seaInnerCount + map[gIdx] : seaInnerMap[gIdx];

                    foreach ((int c00, int c10, int c01, int c11) in scratch.SeaInnerQuads)
                    {
                        int a = ResolveSeaInner(c00);
                        int b = ResolveSeaInner(c10);
                        int c = ResolveSeaInner(c01);
                        int d = ResolveSeaInner(c11);
                        scratch.SeaIndices.Add(a);
                        scratch.SeaIndices.Add(c);
                        scratch.SeaIndices.Add(b);
                        scratch.SeaIndices.Add(b);
                        scratch.SeaIndices.Add(c);
                        scratch.SeaIndices.Add(d);
                    }
                }

                bool AboveSea(int landIdx) =>
                    fineHeights[landIdx] > inlandSeaCullMeters && coarseHeights[landIdx] > inlandSeaCullMeters;

                for (int j = 0; j < cells; j++)
                {
                    for (int i = 0; i < cells; i++)
                    {
                        if (!data.QuadEmit[j * cells + i])
                            continue;
                        int ma = map[j * side + i];
                        int mb = map[j * side + i + 1];
                        int mc = map[(j + 1) * side + i];
                        int md = map[(j + 1) * side + i + 1];
                        if (AboveSea(ma) && AboveSea(mb) && AboveSea(mc) && AboveSea(md))
                            continue;
                        int a = seaInnerCount + ma;
                        int b = seaInnerCount + mb;
                        int c = seaInnerCount + mc;
                        int d = seaInnerCount + md;
                        scratch.SeaIndices.Add(a);
                        scratch.SeaIndices.Add(c);
                        scratch.SeaIndices.Add(b);
                        scratch.SeaIndices.Add(b);
                        scratch.SeaIndices.Add(c);
                        scratch.SeaIndices.Add(d);
                    }
                }

                if (scratch.SeaIndices.Count > 0)
                {
                    int totalSeaVerts = seaInnerCount + nonSkirtCount;
                    seaVertices = new Vector3[totalSeaVerts];
                    seaUv = new Vector2[totalSeaVerts];
                    seaIndices = scratch.SeaIndices.ToArray();

                    if (seaInnerCount > 0)
                    {
                        Parallel.For(0, seaInnerCount, BackgroundParallelOptions, idx =>
                        {
                            double e = scratch.SeaInnerEast[idx], n = scratch.SeaInnerNorth[idx];
                            GlobeGeodesy.Frame surface = globe.SurfaceAt(e, n);
                            Vec3 origin = frame.ToLocal(surface.Origin);
                            Vec3 up = frame.ToLocalVector(surface.Up);
                            seaVertices[idx] = SimBridge.ToGodot(origin + up * 0.3);
                            seaUv[idx] = new Vector2((float)(e - anchorEast), (float)(anchorNorth - n));
                        });
                    }

                    Parallel.For(0, nonSkirtCount, BackgroundParallelOptions, idx =>
                    {
                        ref readonly GlobeGeodesy.Frame surface = ref landFrames[idx];
                        seaVertices[seaInnerCount + idx] = SimBridge.ToGodot(surface.Origin + surface.Up * 0.3);
                        seaUv[seaInnerCount + idx] = gridUv![idx];
                    });

                    globeBytes += seaVertices.Length * 5 * sizeof(float) + seaIndices.Length * sizeof(int);
                }

                projectionMs = ElapsedMilliseconds(projStart);

                long globeStart = Stopwatch.GetTimestamp();
                ProjectGlobeRingLand(
                    landFrames, projectedCoarsePos, projectedCoarseNrm,
                    data, map, ringHasParent,
                    vertices, normals, custom0, custom1,
                    fineHeights, coarseHeights, coarseNormals,
                    hasMorph, morphStarts, morphEnds,
                    scratch.SkirtSourceList, nonSkirtCount,
                    gridUv!, geographicUv);
                globeGeoMs = ElapsedMilliseconds(globeStart);

                globeBytes += gridUv!.Length * 2 * sizeof(float);
                if (geographicUv is not null)
                    globeBytes += geographicUv.Length * 2 * sizeof(float);
            }

            geometryMs = baseGeoMs + globeGeoMs;

            var layout = new BuiltRingLayout
            {
                Ring = ring,
                VertexIndexMap = map,
                QuadEmit = data.QuadEmit,
                AnchorEast = anchorEast,
                AnchorNorth = anchorNorth,
            };

            return new RingBuildResult
            {
                RingIndex = ringIndex,
                Signature = data.Signature,
                Land = landBuf,
                SeaVertices = seaVertices,
                SeaUv = seaUv,
                SeaIndices = seaIndices,
                GlobeBytes = globeBytes,
                Vertices = vertexCount,
                NonSkirtVertices = nonSkirtCount,
                Triangles = indexCount / 3,
                Layout = layout,
                HasRockPotential = hasRockPotential,
                AnchorEast = anchorEast,
                AnchorNorth = anchorNorth,
            };
        }
        finally
        {
            ArrayPool<double>.Shared.Return(vertEast);
            ArrayPool<double>.Shared.Return(vertNorth);
            ArrayPool<float>.Shared.Return(fineHeights);
            ArrayPool<float>.Shared.Return(coarseHeights);
            ArrayPool<Vector3>.Shared.Return(coarseNormals);
            ArrayPool<bool>.Shared.Return(hasMorph);
            ArrayPool<float>.Shared.Return(morphStarts);
            ArrayPool<float>.Shared.Return(morphEnds);
            if (landFrames is not null) ArrayPool<GlobeGeodesy.Frame>.Shared.Return(landFrames);
            if (projectedCoarsePos is not null) ArrayPool<Vector3>.Shared.Return(projectedCoarsePos);
            if (projectedCoarseNrm is not null) ArrayPool<Vector3>.Shared.Return(projectedCoarseNrm);
            if (seaInnerMap is not null) ArrayPool<int>.Shared.Return(seaInnerMap);
        }
    }

    private static void InterpolateParent(
        RingSampleData data, int i, int j, int side, out float height, out Vector3 normal)
    {
        bool oddX = (i & 1) != 0;
        bool oddY = (j & 1) != 0;
        if (!oddX && !oddY)
        {
            int idx = j * side + i;
            height = data.ParentHeights[idx];
            normal = data.ParentNormals[idx];
            return;
        }

        if (oddX && !oddY)
        {
            int l = j * side + (i - 1);
            int r = j * side + (i + 1);
            height = 0.5f * (data.ParentHeights[l] + data.ParentHeights[r]);
            normal = (data.ParentNormals[l] + data.ParentNormals[r]).Normalized();
            return;
        }

        if (!oddX && oddY)
        {
            int s = (j - 1) * side + i;
            int n = (j + 1) * side + i;
            height = 0.5f * (data.ParentHeights[s] + data.ParentHeights[n]);
            normal = (data.ParentNormals[s] + data.ParentNormals[n]).Normalized();
            return;
        }

        // Odd-odd center: parent quad diagonal b-c connects (i+1, j-1) and (i-1, j+1).
        int b = (j - 1) * side + (i + 1);
        int c = (j + 1) * side + (i - 1);
        height = 0.5f * (data.ParentHeights[b] + data.ParentHeights[c]);
        normal = (data.ParentNormals[b] + data.ParentNormals[c]).Normalized();
    }

    private static void CollectRing0InnerBoundaryEdges(
        RingSampleData ring0, int[] map, List<(int A, int B)> edges)
    {
        int cells = ring0.Ring.CellsPerSide;
        int side = ring0.Ring.VerticesPerSide;
        bool[] emit = ring0.QuadEmit;

        for (int j = 0; j < cells; j++)
        {
            for (int i = 0; i < cells; i++)
            {
                if (!emit[j * cells + i])
                    continue;
                int a = map[j * side + i];
                int b = map[j * side + i + 1];
                int c = map[(j + 1) * side + i];
                int d = map[(j + 1) * side + i + 1];

                // If an interior neighbor quad was skipped, add a skirt along the shared edge.
                if (j > 0 && !emit[(j - 1) * cells + i])
                    edges.Add((a, b));
                if (j < cells - 1 && !emit[(j + 1) * cells + i])
                    edges.Add((d, c));
                if (i > 0 && !emit[j * cells + (i - 1)])
                    edges.Add((c, a));
                if (i < cells - 1 && !emit[j * cells + (i + 1)])
                    edges.Add((b, d));
            }
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static void ProjectGlobeRingLand(
        GlobeGeodesy.Frame[] landFrames,
        Vector3[] projectedCoarsePos,
        Vector3[] projectedCoarseNrm,
        RingSampleData data,
        int[] map,
        bool ringHasParent,
        Vector3[] land,
        Vector3[] normals,
        float[] custom0,
        float[] custom1,
        float[] fineHeights,
        float[] coarseHeights,
        Vector3[] coarseNormals,
        bool[] hasMorph,
        float[] morphStarts,
        float[] morphEnds,
        List<int> skirtSourceList,
        int nonSkirtCount,
        Vector2[] gridUv,
        Vector2[]? geographicUv)
    {
        // First project every non-skirt vertex's fine position and fine normal, plus even-even coarse position/normal.
        Parallel.For(0, nonSkirtCount, BackgroundParallelOptions, i =>
        {
            ref readonly GlobeGeodesy.Frame surface = ref landFrames[i];
            land[i] = SimBridge.ToGodot(surface.Origin + surface.Up * fineHeights[i]);
            Vector3 fn = normals[i];
            normals[i] = SimBridge.ToGodot(
                surface.East * fn.X + surface.North * -fn.Z + surface.Up * fn.Y).Normalized();

            if (hasMorph[i])
            {
                projectedCoarsePos[i] = SimBridge.ToGodot(surface.Origin + surface.Up * coarseHeights[i]);
                Vector3 cn = coarseNormals[i];
                projectedCoarseNrm[i] = SimBridge.ToGodot(
                    surface.East * cn.X + surface.North * -cn.Z + surface.Up * cn.Y).Normalized();
            }
        });

        // For odd vertices in each ring's morph zone, compute exact parent-chord projected position/normal
        // so Ring k's morphed edge sits identically on Ring k+1's ellipsoid triangle (0.000 mm curvature sagitta).
        if (ringHasParent)
        {
            int side = data.Ring.VerticesPerSide;
            Parallel.For(0, side, BackgroundParallelOptions, j =>
            {
                for (int i = 0; i < side; i++)
                {
                    int vIdx = map[j * side + i];
                    if (vIdx < 0 || !hasMorph[vIdx])
                        continue;

                    bool oddX = (i & 1) != 0;
                    bool oddY = (j & 1) != 0;
                    Vector3 cp;
                    Vector3 cn;
                    if (!oddX && !oddY)
                    {
                        cp = projectedCoarsePos[vIdx];
                        cn = projectedCoarseNrm[vIdx];
                    }
                    else if (oddX && !oddY)
                    {
                        int a = map[j * side + (i - 1)];
                        int b = map[j * side + (i + 1)];
                        cp = 0.5f * (projectedCoarsePos[a] + projectedCoarsePos[b]);
                        cn = (projectedCoarseNrm[a] + projectedCoarseNrm[b]).Normalized();
                    }
                    else if (!oddX && oddY)
                    {
                        int a = map[(j - 1) * side + i];
                        int b = map[(j + 1) * side + i];
                        cp = 0.5f * (projectedCoarsePos[a] + projectedCoarsePos[b]);
                        cn = (projectedCoarseNrm[a] + projectedCoarseNrm[b]).Normalized();
                    }
                    else
                    {
                        int b = map[(j - 1) * side + (i + 1)];
                        int c = map[(j + 1) * side + (i - 1)];
                        cp = 0.5f * (projectedCoarsePos[b] + projectedCoarsePos[c]);
                        cn = (projectedCoarseNrm[b] + projectedCoarseNrm[c]).Normalized();
                    }

                    Vector3 dp = cp - land[vIdx];
                    Vector3 dn = cn - normals[vIdx];
                    int c4 = vIdx * 4;
                    custom0[c4] = dp.X;
                    custom0[c4 + 1] = dp.Y;
                    custom0[c4 + 2] = dp.Z;
                    custom0[c4 + 3] = morphStarts[vIdx];
                    custom1[c4] = dn.X;
                    custom1[c4 + 1] = dn.Y;
                    custom1[c4 + 2] = dn.Z;
                    custom1[c4 + 3] = morphEnds[vIdx];
                }
            });
        }

        // Project Ring 0 inner downward skirt vertices.
        for (int s = 0; s < skirtSourceList.Count; s++)
        {
            int src = skirtSourceList[s];
            int dst = nonSkirtCount + s;
            ref readonly GlobeGeodesy.Frame surface = ref landFrames[src];
            land[dst] = SimBridge.ToGodot(surface.Origin + surface.Up * (fineHeights[src] - InnerSkirtMeters));
            normals[dst] = normals[src];
            gridUv[dst] = gridUv[src];
            if (geographicUv is not null)
                geographicUv[dst] = geographicUv[src];
        }
    }

    private static double ElapsedMilliseconds(long startTimestamp) =>
        (Stopwatch.GetTimestamp() - startTimestamp) * 1000.0 / Stopwatch.Frequency;

    /// <summary>
    /// Samples the rendered clipmap mesh triangle at absolute ENU (east, north), applying the
    /// exact GPU vertex-shader geomorph so probes measure the true rendered height and normal.
    /// Used only by TerrainLodCapture.
    /// </summary>
    internal bool SampleRenderedSurface(
        double east, double north, double focusEast, double focusNorth,
        out double height, out Vector3 normal, out string ringLabel)
    {
        height = 0.0;
        normal = Vector3.Up;
        ringLabel = "far";
        if (_builtRingCount <= 0)
            return false;

        for (int k = 0; k < _builtRingCount; k++)
        {
            if (_builtLayouts[k] is not { } layout
                || _ringMeshes[k, _ringFrontSlot[k]] is not { } mesh
                || mesh.GetSurfaceCount() == 0)
                continue;

            TerrainLodMath.ClipmapRing ring = layout.Ring;
            if (east < ring.MinEast || east > ring.MaxEast || north < ring.MinNorth || north > ring.MaxNorth)
                continue;

            int cells = ring.CellsPerSide;
            int side = ring.VerticesPerSide;
            int i = Math.Clamp((int)Math.Floor((east - ring.MinEast) / ring.StepMeters), 0, cells - 1);
            int j = Math.Clamp((int)Math.Floor((north - ring.MinNorth) / ring.StepMeters), 0, cells - 1);
            if (!layout.QuadEmit[j * cells + i])
                continue;

            int a = layout.VertexIndexMap[j * side + i];
            int b = layout.VertexIndexMap[j * side + i + 1];
            int c = layout.VertexIndexMap[(j + 1) * side + i];
            int d = layout.VertexIndexMap[(j + 1) * side + i + 1];

            using var arrays = mesh.SurfaceGetArrays(0);
            var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
            var c0 = arrays[(int)Mesh.ArrayType.Custom0].AsFloat32Array();
            var c1 = arrays[(int)Mesh.ArrayType.Custom1].AsFloat32Array();
            Vector2[]? uvs = Globe is not null ? arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array() : null;

            Vector3 MorphedPos(int idx)
            {
                double ve = uvs is not null ? layout.AnchorEast + uvs[idx].X : vertices[idx].X;
                double vn = uvs is not null ? layout.AnchorNorth - uvs[idx].Y : -vertices[idx].Z;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
            }

            Vector3 MorphedNrm(int idx)
            {
                double ve = uvs is not null ? layout.AnchorEast + uvs[idx].X : vertices[idx].X;
                double vn = uvs is not null ? layout.AnchorNorth - uvs[idx].Y : -vertices[idx].Z;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return (normals[idx] + new Vector3(c1[o], c1[o + 1], c1[o + 2]) * m).Normalized();
            }

            double tx = (east - (ring.MinEast + i * ring.StepMeters)) / ring.StepMeters;
            double ty = (north - (ring.MinNorth + j * ring.StepMeters)) / ring.StepMeters;
            Vector3 v;
            Vector3 n;
            if (tx + ty <= 1.0)
            {
                float wB = (float)tx, wC = (float)ty, wA = 1.0f - wB - wC;
                v = MorphedPos(a) * wA + MorphedPos(b) * wB + MorphedPos(c) * wC;
                n = (MorphedNrm(a) * wA + MorphedNrm(b) * wB + MorphedNrm(c) * wC).Normalized();
            }
            else
            {
                float wC = (float)(1.0 - tx), wB = (float)(1.0 - ty), wD = 1.0f - wB - wC;
                v = MorphedPos(d) * wD + MorphedPos(c) * wC + MorphedPos(b) * wB;
                n = (MorphedNrm(d) * wD + MorphedNrm(c) * wC + MorphedNrm(b) * wB).Normalized();
            }

            ringLabel = $"far_r{k}_{(int)ring.StepMeters}m";
            return ExtractSample(layout, east, north, v, n, out height, out normal);
        }

        return false;
    }

    private bool ExtractSample(
        BuiltRingLayout layout, double east, double north, Vector3 v, Vector3 n, out double height, out Vector3 normal)
    {
        if (Globe is { } globe)
        {
            GlobeGeodesy.Frame anchor = globe.UnitAt(layout.AnchorEast, layout.AnchorNorth).Basis;
            GlobeGeodesy.Frame surface = globe.SurfaceAt(east, north);
            Vec3 ecefPos = anchor.Origin + anchor.ToEcefVector(SimBridge.ToSim(v));
            height = (ecefPos - surface.Origin).Dot(surface.Up);
            Vec3 ecefN = anchor.ToEcefVector(SimBridge.ToSim(n));
            normal = new Vector3(
                (float)ecefN.Dot(surface.East),
                (float)ecefN.Dot(surface.Up),
                (float)-ecefN.Dot(surface.North)).Normalized();
            return true;
        }

        height = v.Y;
        normal = n.Normalized();
        return true;
    }

    public void Shutdown()
    {
        if (_stopping)
            return;

        _stopping = true;
        try
        {
            _work.CompleteAdding();
        }
        catch (ObjectDisposedException)
        {
        }

        _worker?.Join(2000);
        _work.Dispose();

        lock (_cacheGate)
        {
            ClearRingCaches();
        }

        while (_results.TryDequeue(out Result? r))
            DiscardResult(r);

        FlushDeferredMeshClears();

        for (int k = 0; k < MaxRings; k++)
        {
            if (_pendingRingResults[k] is { } pending)
            {
                RecycleRingBuildResult(pending);
                _pendingRingResults[k] = null;
            }
            if (_builtLayouts[k] is { } layout)
            {
                layout.ReturnPooled();
                _builtLayouts[k] = null;
            }
        }
    }
}
