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
/// Heights are sampled incrementally on the main thread with a per-ring world-grid sample
/// cache (~95 % reuse on steady-flight shifts); mesh assembly and globe projection run on
/// one background thread. Still renders in a single draw call.
/// </summary>
public sealed partial class FarTerrainLod : Node3D
{
    /// <summary>Inside the 10 km near-chunk disc; hidden overlap plus a skirt.</summary>
    public const double InnerRadiusMeters = TerrainLodMath.FarInnerCutoutMeters;

    public const double MinOuterRadiusMeters = 30_000.0;
    public const double MaxOuterRadiusMeters = 200_000.0;
    internal const double HorizonProbeRadiusMeters = 380_000.0;

    private const double InnerSkirtMeters = 40.0;
    private const double RangeThresholdMeters = 1_000.0;

    private const Mesh.ArrayFormat MorphVertexFormat = (Mesh.ArrayFormat)(
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom0Shift) |
        ((ulong)Mesh.ArrayCustomFormat.RgbaFloat << (int)Mesh.ArrayFormat.FormatCustom1Shift));

    private sealed class RingSampleData
    {
        public required TerrainLodMath.ClipmapRing Ring { get; init; }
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
        public required long Generation { get; init; }
        public required RingSampleData[] Rings { get; init; }
        public double SampleMilliseconds { get; set; }
    }

    private readonly record struct JobRequest(double East, double North, double Outer, long Generation);

    private sealed class BuiltRingLayout
    {
        public required TerrainLodMath.ClipmapRing Ring { get; init; }
        public required int[] VertexIndexMap { get; init; } // Side*Side -> mesh vertex index or -1
        public required bool[] QuadEmit { get; init; }
    }

    private sealed class Result
    {
        public required ArrayMesh Mesh { get; init; }
        public ArrayMesh? Sea { get; init; }
        public int GlobeBytes { get; init; }
        public required double East { get; init; }
        public required double North { get; init; }
        public required double Outer { get; init; }
        public required int Vertices { get; init; }
        public required int NonSkirtVertices { get; init; }
        public required int Triangles { get; init; }
        public required long Generation { get; init; }
        public required double SampleMilliseconds { get; init; }
        public required double BuildMilliseconds { get; init; }
        public required BuiltRingLayout[] Layouts { get; init; }
        public required bool HasRockPotential { get; init; }
    }

    private sealed record GlobeProjection(
        GlobeGeodesy.Frame[] Land, ArrayMesh Sea, Vector2[] LandUv, Vector2[]? GeographicUv,
        int Bytes, double Milliseconds, double SeaSubmitMilliseconds) : IDisposable
    {
        public void Dispose() => ArrayPool<GlobeGeodesy.Frame>.Shared.Return(Land);
    }

    private readonly BlockingCollection<JobRequest> _work = new();
    private readonly ConcurrentQueue<Result> _results = new();
    private readonly RingCache?[] _ringCaches = new RingCache?[6];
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

    private MeshInstance3D _node = null!;
    private ShaderMaterial _rockMaterial = null!;
    private ShaderMaterial _lowlandMaterial = null!;
    private Thread? _worker;
    private volatile bool _stopping;

    private double _mapHalfExtent;
    private double _focusEast;
    private double _focusNorth;
    private double _outer = 40_000.0;
    private double _builtEast;
    private double _builtNorth;
    private double _builtSnapEast = double.NaN;
    private double _builtSnapNorth = double.NaN;
    private double _builtNearEast = double.NaN;
    private double _builtNearNorth = double.NaN;
    private double _builtOuter = double.NaN;
    private BuiltRingLayout[]? _builtLayouts;
    private int _builtNonSkirtVertices;
    private bool _hasMesh;
    private volatile bool _workerBusy;
    private bool _ready;

    private int _vertexCount;
    private int _triangleCount;
    private int _globeBytes;
    private int _rebuildCount;
    private double _lastSampleMilliseconds;
    private double _lastBuildMilliseconds;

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

        _node = new MeshInstance3D
        {
            Name = "FarTerrain",
            MaterialOverride = _rockMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 2_048.0f,
        };
        if (Globe is null)
            _node.SetInstanceShaderParameter("curvature", 1.0f);
        _node.SetInstanceShaderParameter("near_cutout", 0.0f);
        AddChild(_node);

        _worker = new Thread(WorkerLoop)
        {
            IsBackground = true,
            Name = "Far terrain meshing",
        };
        _worker.Start();
        _ready = true;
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

    internal void SetLodTint() =>
        _node?.SetInstanceShaderParameter("lod_tint", new Vector3(0.35f, 0.1f, 0.8f));

    public bool IsPending => _workerBusy || !_results.IsEmpty;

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

        DrainResults();
        _focusEast = eastMeters;
        _focusNorth = northMeters;
        _outer = ClampOuter(outerMeters, Globe);

        long prewarmStart = Stopwatch.GetTimestamp();
        long gen = Interlocked.Read(ref _cacheGeneration);
        Job job = CreateJob(_focusEast, _focusNorth, _outer, gen);
        lock (_cacheGate)
        {
            if (_workerCacheGeneration != gen)
            {
                Array.Clear(_ringCaches, 0, _ringCaches.Length);
                _workerCacheGeneration = gen;
            }

            SampleJobRings(job);
        }

        _lastSampleMilliseconds = ElapsedMilliseconds(prewarmStart);
        job.SampleMilliseconds = _lastSampleMilliseconds;
        Result result = BuildMesh(job);
        Apply(result);
        double totalMs = ElapsedMilliseconds(prewarmStart);
        GD.Print($"[far] prewarm {result.Vertices} vertices, "
                 + $"{result.Triangles} triangles, {job.Rings.Length} rings, "
                 + $"outer {result.Outer / 1000.0:0} km, "
                 + $"sample {result.SampleMilliseconds:0.0} ms, "
                 + $"mesh {result.BuildMilliseconds:0.0} ms, "
                 + $"{ResidentMegabytes:0.00} MB, total {totalMs:0.0} ms");
    }

    public override void _Process(double delta)
    {
        if (!_ready)
            return;

        DrainResults();

        if (!_workerBusy)
            MaybeStart();
    }

    private void MaybeStart()
    {
        double snapE = TerrainLodMath.SnapCenter(_focusEast, TerrainLodMath.FarBaseStepMeters);
        double snapN = TerrainLodMath.SnapCenter(_focusNorth, TerrainLodMath.FarBaseStepMeters);
        double nearE = TerrainLodMath.SnapNearCenter(_focusEast);
        double nearN = TerrainLodMath.SnapNearCenter(_focusNorth);
        bool moved = !_hasMesh
            || snapE != _builtSnapEast || snapN != _builtSnapNorth
            || nearE != _builtNearEast || nearN != _builtNearNorth;
        bool rangeChanged = double.IsNaN(_builtOuter)
            || Math.Abs(_outer - _builtOuter) > RangeThresholdMeters;
        if (!moved && !rangeChanged)
            return;

        long gen = Interlocked.Read(ref _cacheGeneration);
        double outer = ClampOuter(_outer, Globe);
        _workerBusy = true;
        try
        {
            _work.Add(new JobRequest(_focusEast, _focusNorth, outer, gen));
        }
        catch (InvalidOperationException)
        {
            _workerBusy = false;
        }
    }

    private void SampleJobRings(Job job)
    {
        for (int r = job.Rings.Length - 1; r >= 0; r--)
        {
            int side = job.Rings[r].Ring.VerticesPerSide;
            Func<double, double, double> ringSampler = GetRingHeightSampler(r);
            Func<double, double, double>? parentSampler = r < job.Rings.Length - 1
                ? GetRingHeightSampler(r + 1)
                : null;
            RingSampleData? outerData = r < job.Rings.Length - 1 ? job.Rings[r + 1] : null;
            int ringIdx = r;
            Parallel.For(0, side, row =>
                SampleRow(job, ringIdx, row, ringSampler, parentSampler, outerData));
            StoreRingCache(r, job.Rings[r]);
        }
    }

    private static Job CreateJob(double east, double north, double outer, long generation)
    {
        var ringSpecs = TerrainLodMath.BuildClipmapRings(east, north, outer);
        var rings = new RingSampleData[ringSpecs.Length];

        for (int k = 0; k < ringSpecs.Length; k++)
        {
            var r = ringSpecs[k];
            int cells = r.CellsPerSide;
            int side = r.VerticesPerSide;
            var quadEmit = new bool[cells * cells];
            var vertActive = new bool[side * side];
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
            for (int v = 0; v < vertActive.Length; v++)
            {
                if (vertActive[v]) activeCount++;
            }

            rings[k] = new RingSampleData
            {
                Ring = r,
                QuadEmit = quadEmit,
                VertActive = vertActive,
                Heights = new float[side * side],
                Normals = new Vector3[side * side],
                ParentValid = new bool[side * side],
                ParentHeights = new float[side * side],
                ParentNormals = new Vector3[side * side],
                ActiveVertexCount = activeCount,
                EmittedQuadCount = emitted,
            };
        }

        return new Job
        {
            East = east,
            North = north,
            Outer = outer,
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
        RingSampleData? outerData = null)
    {
        RingSampleData data = job.Rings[ringIndex];
        TerrainLodMath.ClipmapRing ring = data.Ring;
        int side = ring.VerticesPerSide;
        bool hasParent = ringIndex < job.Rings.Length - 1;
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
        if (outerData is not null && (j & 1) == 0 && (gy & 1) == 0)
        {
            outerSide = outerData.Ring.VerticesPerSide;
            outerMinGridX = outerData.Ring.MinGridX;
            long oj = (gy >> 1) - outerData.Ring.MinGridY;
            if (oj >= 0 && oj < outerSide)
                outerOj = oj;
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
                    else if (outerOj >= 0 && outerData is not null)
                    {
                        long oi = (gx >> 1) - outerMinGridX;
                        if (oi >= 0 && oi < outerSide)
                        {
                            int oIdx = (int)(outerOj * outerSide + oi);
                            if (outerData.VertActive[oIdx])
                            {
                                data.ParentHeights[idx] = outerData.Heights[oIdx];
                                data.ParentNormals[idx] = outerData.Normals[oIdx];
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

    private void DrainResults()
    {
        if (_results.IsEmpty)
            return;

        long start = Stopwatch.GetTimestamp();
        while (_results.TryDequeue(out Result? result))
        {
            _workerBusy = false;
            Apply(result);
        }

        double elapsed = ElapsedMilliseconds(start);
        StreamBudget.Consume(elapsed);
        PerfTrace.AddFar(elapsed);
    }

    private void Apply(Result result)
    {
        _node.Mesh = result.Mesh;
        _node.MaterialOverride = result.HasRockPotential ? _rockMaterial : _lowlandMaterial;
        if (result.HasRockPotential)
            _node.SetInstanceShaderParameter("rock_chunk_enable", 1.0f);
        Globe?.Place(_node, result.East, result.North, gridUv: true, exactMesh: true);
        if (GlobeSea is not null)
        {
            GlobeSea.Mesh = result.Sea;
            Globe?.Place(GlobeSea, result.East, result.North, gridUv: true, exactMesh: true);
            if (GlobeSea.MaterialOverride is ShaderMaterial seaMaterial)
                seaMaterial.SetShaderParameter("globe_outer_m", (float)result.Outer);
        }

        _builtEast = result.East;
        _builtNorth = result.North;
        _builtSnapEast = TerrainLodMath.SnapCenter(result.East, TerrainLodMath.FarBaseStepMeters);
        _builtSnapNorth = TerrainLodMath.SnapCenter(result.North, TerrainLodMath.FarBaseStepMeters);
        _builtNearEast = TerrainLodMath.SnapNearCenter(result.East);
        _builtNearNorth = TerrainLodMath.SnapNearCenter(result.North);
        if (result.Generation == Interlocked.Read(ref _cacheGeneration))
            _builtOuter = result.Outer;
        _builtLayouts = result.Layouts;
        _builtNonSkirtVertices = result.NonSkirtVertices;
        _hasMesh = true;
        _vertexCount = result.Vertices;
        _triangleCount = result.Triangles;
        _globeBytes = result.GlobeBytes;
        _lastSampleMilliseconds = result.SampleMilliseconds;
        _lastBuildMilliseconds = result.BuildMilliseconds;
        _rebuildCount++;
        if (_rebuildCount <= 2 || _rebuildCount % 10 == 0)
        {
            GD.Print($"[far] {result.Vertices} vertices, {result.Triangles} triangles, "
                     + $"outer {result.Outer / 1000.0:0} km, "
                     + $"sample {result.SampleMilliseconds:0.0} ms, "
                     + $"mesh {result.BuildMilliseconds:0.0} ms, "
                     + $"{ResidentMegabytes:0.00} MB, rebuild {_rebuildCount}");
        }
    }

    internal bool ReportGlobeOverlap(Func<double, double, float?> nearHeight)
    {
        if (Globe is null || _node.Mesh is not ArrayMesh mesh || GlobeSea?.Mesh is not ArrayMesh sea)
            throw new InvalidOperationException("Globe overlap requires prewarmed land and sea meshes.");

        using var landArrays = mesh.SurfaceGetArrays(0);
        using var seaArrays = sea.SurfaceGetArrays(0);
        var grid = landArrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
        var land = landArrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var seaGrid = seaArrays[(int)Mesh.ArrayType.TexUV].AsVector2Array();
        int nonSkirt = _builtNonSkirtVertices;
        int ringOffset = seaGrid.Length - nonSkirt;
        int matched = 0;
        for (int i = 0; i < nonSkirt; i++)
            if (grid[i] == seaGrid[ringOffset + i])
                matched++;

        double max = 0, sum = 0, highest = double.NegativeInfinity;
        int count = 0, expected = 0;
        double nearMinE = TerrainLodMath.SnapNearCenter(_builtEast) - TerrainLodMath.NearHalfMeters + 50.0;
        double nearMaxE = TerrainLodMath.SnapNearCenter(_builtEast) + TerrainLodMath.NearHalfMeters - 50.0;
        double nearMinN = TerrainLodMath.SnapNearCenter(_builtNorth) - TerrainLodMath.NearHalfMeters + 50.0;
        double nearMaxN = TerrainLodMath.SnapNearCenter(_builtNorth) + TerrainLodMath.NearHalfMeters - 50.0;
        for (int i = 0; i < nonSkirt; i += 4)
        {
            double ve = _builtEast + grid[i].X;
            double vn = _builtNorth - grid[i].Y;
            if (ve < nearMinE || ve > nearMaxE || vn < nearMinN || vn > nearMaxN)
                continue;
            expected++;
            if (nearHeight(ve, vn) is not float y)
                continue;
            float separation = (_node.GlobalTransform * land[i]).Y - y;
            max = Math.Max(max, Math.Abs(separation));
            sum += Math.Abs(separation);
            highest = Math.Max(highest, separation);
            count++;
        }
        GD.Print(FormattableString.Invariant(
            $"[globe-terrain-check] far land/sea shared grid samples={matched}/{nonSkirt}; near/far overlap absolute max/mean={max * 1000:F3}/{sum / Math.Max(1, count) * 1000:F3}mm maxSigned={highest * 1000:F3}mm (n={count}/{expected})"));
        return matched == nonSkirt && count == expected && count > 0;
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
                Job job = CreateJob(request.East, request.North, request.Outer, request.Generation);
                long sampleStart = Stopwatch.GetTimestamp();
                lock (_cacheGate)
                {
                    if (_workerCacheGeneration != request.Generation)
                    {
                        Array.Clear(_ringCaches, 0, _ringCaches.Length);
                        _workerCacheGeneration = request.Generation;
                    }

                    SampleJobRings(job);
                }

                job.SampleMilliseconds = ElapsedMilliseconds(sampleStart);
                _results.Enqueue(BuildMesh(job));
            }
            catch (Exception error)
            {
                _workerBusy = false;
                GD.PushError($"Far terrain mesh build failed: {error}");
            }
        }
    }

    private Result BuildMesh(Job job)
    {
        long start = Stopwatch.GetTimestamp();
        int ringCount = job.Rings.Length;

        // First count non-skirt vertices and build per-ring index maps.
        int nonSkirtCount = 0;
        int totalQuads = 0;
        var layouts = new BuiltRingLayout[ringCount];
        for (int k = 0; k < ringCount; k++)
        {
            RingSampleData data = job.Rings[k];
            int side = data.Ring.VerticesPerSide;
            var map = new int[side * side];
            Array.Fill(map, -1);
            for (int v = 0; v < data.VertActive.Length; v++)
            {
                if (data.VertActive[v])
                    map[v] = nonSkirtCount++;
            }
            totalQuads += data.EmittedQuadCount;
            layouts[k] = new BuiltRingLayout
            {
                Ring = data.Ring,
                VertexIndexMap = map,
                QuadEmit = data.QuadEmit,
            };
        }

        // Collect inner cutout boundary edges of Ring 0 for the downward skirt.
        var skirtEdges = CollectRing0InnerBoundaryEdges(job.Rings[0], layouts[0].VertexIndexMap);
        var skirtSourceToIndex = new Dictionary<int, int>();
        var skirtSourceList = new List<int>();
        foreach ((int a, int b) in skirtEdges)
        {
            if (!skirtSourceToIndex.ContainsKey(a))
            {
                skirtSourceToIndex[a] = nonSkirtCount + skirtSourceList.Count;
                skirtSourceList.Add(a);
            }
            if (!skirtSourceToIndex.ContainsKey(b))
            {
                skirtSourceToIndex[b] = nonSkirtCount + skirtSourceList.Count;
                skirtSourceList.Add(b);
            }
        }

        int vertexCount = nonSkirtCount + skirtSourceList.Count;
        int indexCount = (totalQuads + skirtEdges.Count) * 6;
        var vertices = new Vector3[vertexCount];
        var normals = new Vector3[vertexCount];
        var custom0 = new float[vertexCount * 4]; // (dPos.xyz, -morphStart)
        var custom1 = new float[vertexCount * 4]; // (dNrm.xyz, morphEnd)
        var indices = new int[indexCount];

        // Track absolute world (east, north) for each non-skirt vertex (needed for globe projection).
        var vertEast = new double[nonSkirtCount];
        var vertNorth = new double[nonSkirtCount];
        var fineHeights = new float[nonSkirtCount];
        var coarseHeights = new float[nonSkirtCount];
        var coarseNormals = new Vector3[nonSkirtCount];
        var hasMorph = new bool[nonSkirtCount];
        var morphStarts = new float[nonSkirtCount];
        var morphEnds = new float[nonSkirtCount];

        int half = TerrainLodMath.ClipmapHalfCells;
        int idxCursor = 0;
        bool hasRockPotential = false;

        for (int k = 0; k < ringCount; k++)
        {
            RingSampleData data = job.Rings[k];
            TerrainLodMath.ClipmapRing ring = data.Ring;
            int side = ring.VerticesPerSide;
            int cells = ring.CellsPerSide;
            int[] map = layouts[k].VertexIndexMap;
            bool ringHasParent = k < ringCount - 1;
            float mStart = (float)ring.MorphStartMeters;
            float mEnd = (float)ring.MorphEndMeters;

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

                    bool inMorphZone = ringHasParent && Math.Max(Math.Abs(i - half), Math.Abs(j - half)) >= TerrainLodMath.ParentSampleMinSteps;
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
        }

        // Populate Ring 0 inner downward skirt vertices and quads.
        for (int s = 0; s < skirtSourceList.Count; s++)
        {
            int src = skirtSourceList[s];
            int dst = nonSkirtCount + s;
            Vector3 v = vertices[src];
            vertices[dst] = new Vector3(v.X, v.Y - (float)InnerSkirtMeters, v.Z);
            normals[dst] = normals[src];
            // Skirt is at r ~ 7.2 km (inside Ring 0 morphStart = 12 km), so morph = 0.
        }

        foreach ((int a, int b) in skirtEdges)
        {
            int sa = skirtSourceToIndex[a];
            int sb = skirtSourceToIndex[b];
            indices[idxCursor++] = a;
            indices[idxCursor++] = b;
            indices[idxCursor++] = sa;
            indices[idxCursor++] = b;
            indices[idxCursor++] = sb;
            indices[idxCursor++] = sa;
        }

        double geometryMs = ElapsedMilliseconds(start);
        double projectionMs = 0, seaSubmitMs = 0, globeGeometryMs = 0;
        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        ArrayMesh? sea = null;
        int globeBytes = 0;

        if (Globe is { } globe)
        {
            using GlobeProjection projection = ProjectGlobeSurfaces(
                globe, job, layouts, vertEast, vertNorth, fineHeights, coarseHeights, nonSkirtCount);
            projectionMs = projection.Milliseconds;
            seaSubmitMs = projection.SeaSubmitMilliseconds;
            var gridUv = new Vector2[vertexCount];
            var geographicUv = projection.GeographicUv is not null ? new Vector2[vertexCount] : null;
            long globeStart = Stopwatch.GetTimestamp();
            ProjectGlobeLand(
                projection, job, layouts,
                vertices, normals, custom0, custom1,
                fineHeights, coarseHeights, coarseNormals,
                hasMorph, morphStarts, morphEnds,
                skirtSourceList, nonSkirtCount,
                gridUv, geographicUv);
            globeGeometryMs = ElapsedMilliseconds(globeStart);
            sea = projection.Sea;
            arrays[(int)Mesh.ArrayType.TexUV] = gridUv;
            globeBytes = projection.Bytes + gridUv.Length * 2 * sizeof(float);
            if (geographicUv is not null)
            {
                arrays[(int)Mesh.ArrayType.TexUV2] = geographicUv;
                globeBytes += geographicUv.Length * 2 * sizeof(float);
            }
        }

        arrays[(int)Mesh.ArrayType.Vertex] = vertices;
        arrays[(int)Mesh.ArrayType.Normal] = normals;
        arrays[(int)Mesh.ArrayType.Custom0] = custom0;
        arrays[(int)Mesh.ArrayType.Custom1] = custom1;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays, flags: MorphVertexFormat);
        double buildMs = ElapsedMilliseconds(start);
        if (PerfTrace.GlobeStages)
            GD.Print(FormattableString.Invariant(
                $"[globe-stages] far geometry={geometryMs + globeGeometryMs:F3} projection={projectionMs:F3} land submit={buildMs - geometryMs - globeGeometryMs - projectionMs:F3} sea submit={seaSubmitMs:F3} ms"));

        return new Result
        {
            Mesh = mesh,
            Sea = sea,
            GlobeBytes = globeBytes,
            East = job.East,
            North = job.North,
            Outer = job.Outer,
            Vertices = vertexCount,
            NonSkirtVertices = nonSkirtCount,
            Triangles = indexCount / 3,
            Generation = job.Generation,
            SampleMilliseconds = job.SampleMilliseconds,
            BuildMilliseconds = buildMs,
            Layouts = layouts,
            HasRockPotential = hasRockPotential,
        };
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

    private static List<(int A, int B)> CollectRing0InnerBoundaryEdges(RingSampleData ring0, int[] map)
    {
        var edges = new List<(int, int)>(128);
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

        return edges;
    }

    private GlobeProjection ProjectGlobeSurfaces(
        GlobeRender globe, Job job, BuiltRingLayout[] layouts,
        double[] vertEast, double[] vertNorth,
        float[] fineHeights, float[] coarseHeights, int nonSkirtCount)
    {
        long start = Stopwatch.GetTimestamp();
        var frame = globe.UnitAt(job.East, job.North).Basis;
        bool wantGeoUv = GeographicHeightByRing is not null;

        // Build inner sea fill for the skipped circular cutout of Ring 0 so sea has no hole.
        RingSampleData ring0 = job.Rings[0];
        int cells0 = ring0.Ring.CellsPerSide;
        int side0 = ring0.Ring.VerticesPerSide;
        int[] map0 = layouts[0].VertexIndexMap;
        var seaInnerMap = new int[side0 * side0];
        Array.Fill(seaInnerMap, -1);
        var seaInnerEast = new List<double>(1024);
        var seaInnerNorth = new List<double>(1024);
        var seaInnerQuads = new List<(int A, int B, int C, int D)>(1024);

        for (int j = 0; j < cells0; j++)
        {
            for (int i = 0; i < cells0; i++)
            {
                if (ring0.QuadEmit[j * cells0 + i])
                    continue;
                int c00 = j * side0 + i;
                int c10 = c00 + 1;
                int c01 = c00 + side0;
                int c11 = c01 + 1;
                EnsureSeaInnerVertex(c00, i, j);
                EnsureSeaInnerVertex(c10, i + 1, j);
                EnsureSeaInnerVertex(c01, i, j + 1);
                EnsureSeaInnerVertex(c11, i + 1, j + 1);
                seaInnerQuads.Add((c00, c10, c01, c11));
            }
        }

        void EnsureSeaInnerVertex(int gIdx, int i, int j)
        {
            if (map0[gIdx] >= 0 || seaInnerMap[gIdx] >= 0)
                return;
            seaInnerMap[gIdx] = seaInnerEast.Count;
            seaInnerEast.Add(ring0.Ring.MinEast + i * ring0.Ring.StepMeters);
            seaInnerNorth.Add(ring0.Ring.MinNorth + j * ring0.Ring.StepMeters);
        }

        int seaInnerCount = seaInnerEast.Count;
        int totalSeaVerts = seaInnerCount + nonSkirtCount;
        var seaVerts = new Vector3[totalSeaVerts];
        var seaUv = new Vector2[totalSeaVerts];
        var landUv = new Vector2[nonSkirtCount];
        var geographic = wantGeoUv ? new Vector2[nonSkirtCount] : null;
        var land = ArrayPool<GlobeGeodesy.Frame>.Shared.Rent(nonSkirtCount);
        bool complete = false;

        try
        {
            // Project inner sea fill vertices (indices 0 .. seaInnerCount - 1).
            Parallel.For(0, seaInnerCount, idx =>
            {
                double e = seaInnerEast[idx], n = seaInnerNorth[idx];
                var surface = globe.SurfaceAt(e, n);
                var origin = frame.ToLocal(surface.Origin);
                var up = frame.ToLocalVector(surface.Up);
                seaVerts[idx] = SimBridge.ToGodot(origin + up * 0.3);
                seaUv[idx] = new Vector2((float)(e - job.East), (float)(job.North - n));
            });

            // Project all non-skirt land vertices (sea indices seaInnerCount + i match land i).
            Parallel.For(0, nonSkirtCount, idx =>
            {
                double e = vertEast[idx], n = vertNorth[idx];
                Vector2 lonLat = default;
                var surface = geographic is null
                    ? globe.SurfaceAt(e, n)
                    : globe.SurfaceAt(e, n, out lonLat);
                var origin = frame.ToLocal(surface.Origin);
                var up = frame.ToLocalVector(surface.Up);
                var uv = new Vector2((float)(e - job.East), (float)(job.North - n));
                seaVerts[seaInnerCount + idx] = SimBridge.ToGodot(origin + up * 0.3);
                seaUv[seaInnerCount + idx] = uv;
                landUv[idx] = uv;
                land[idx] = new GlobeGeodesy.Frame(
                    origin, frame.ToLocalVector(surface.East), frame.ToLocalVector(surface.North), up);
                if (geographic is not null)
                    geographic[idx] = lonLat;
            });

            // Build sea triangle indices: inner cutout quads + ring quads near or below sea level.
            // Inland mountain quads (> 25 m on all four corners) are completely occluded beneath FarTerrain.
            const float inlandSeaCullMeters = 25.0f;
            int seaQuadTotal = seaInnerQuads.Count;
            var seaIndices = new List<int>((seaQuadTotal + nonSkirtCount) * 6);

            int ResolveSeaInner(int gIdx) =>
                map0[gIdx] >= 0 ? seaInnerCount + map0[gIdx] : seaInnerMap[gIdx];

            foreach ((int c00, int c10, int c01, int c11) in seaInnerQuads)
            {
                int a = ResolveSeaInner(c00);
                int b = ResolveSeaInner(c10);
                int c = ResolveSeaInner(c01);
                int d = ResolveSeaInner(c11);
                seaIndices.Add(a);
                seaIndices.Add(c);
                seaIndices.Add(b);
                seaIndices.Add(b);
                seaIndices.Add(c);
                seaIndices.Add(d);
            }

            bool AboveSea(int landIdx) =>
                fineHeights[landIdx] > inlandSeaCullMeters && coarseHeights[landIdx] > inlandSeaCullMeters;

            for (int k = 0; k < job.Rings.Length; k++)
            {
                RingSampleData data = job.Rings[k];
                int cells = data.Ring.CellsPerSide;
                int side = data.Ring.VerticesPerSide;
                int[] map = layouts[k].VertexIndexMap;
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
                        seaIndices.Add(a);
                        seaIndices.Add(c);
                        seaIndices.Add(b);
                        seaIndices.Add(b);
                        seaIndices.Add(c);
                        seaIndices.Add(d);
                    }
                }
            }

            int[] seaIndexArray = seaIndices.ToArray();
            double projectionMs = ElapsedMilliseconds(start);
            long submitStart = Stopwatch.GetTimestamp();
            using var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = seaVerts;
            arrays[(int)Mesh.ArrayType.TexUV] = seaUv;
            arrays[(int)Mesh.ArrayType.Index] = seaIndexArray;
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            int bytes = seaVerts.Length * 5 * sizeof(float) + seaIndexArray.Length * sizeof(int);
            var projection = new GlobeProjection(
                land, mesh, landUv, geographic, bytes, projectionMs, ElapsedMilliseconds(submitStart));
            complete = true;
            return projection;
        }
        finally
        {
            if (!complete)
                ArrayPool<GlobeGeodesy.Frame>.Shared.Return(land);
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static void ProjectGlobeLand(
        GlobeProjection projection, Job job, BuiltRingLayout[] layouts,
        Vector3[] land, Vector3[] normals, float[] custom0, float[] custom1,
        float[] fineHeights, float[] coarseHeights, Vector3[] coarseNormals,
        bool[] hasMorph, float[] morphStarts, float[] morphEnds,
        List<int> skirtSourceList, int nonSkirtCount,
        Vector2[] landUv, Vector2[]? geographicUv)
    {
        // First project every non-skirt vertex's fine position and fine normal, plus even-even coarse position/normal.
        var projectedCoarsePos = new Vector3[nonSkirtCount];
        var projectedCoarseNrm = new Vector3[nonSkirtCount];

        Parallel.For(0, nonSkirtCount, i =>
        {
            ref readonly var surface = ref projection.Land[i];
            land[i] = SimBridge.ToGodot(surface.Origin + surface.Up * fineHeights[i]);
            Vector3 fn = normals[i];
            normals[i] = SimBridge.ToGodot(
                surface.East * fn.X + surface.North * -fn.Z + surface.Up * fn.Y).Normalized();
            landUv[i] = projection.LandUv[i];
            if (geographicUv is not null && projection.GeographicUv is not null)
                geographicUv[i] = projection.GeographicUv[i];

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
        for (int k = 0; k < job.Rings.Length - 1; k++)
        {
            RingSampleData data = job.Rings[k];
            int side = data.Ring.VerticesPerSide;
            int[] map = layouts[k].VertexIndexMap;
            Parallel.For(0, side, j =>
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
            ref readonly var surface = ref projection.Land[src];
            land[dst] = SimBridge.ToGodot(surface.Origin + surface.Up * (fineHeights[src] - InnerSkirtMeters));
            normals[dst] = normals[src];
            landUv[dst] = landUv[src];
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
        if (_node?.Mesh is not ArrayMesh mesh || _builtLayouts is not { Length: > 0 } layouts)
            return false;

        for (int k = 0; k < layouts.Length; k++)
        {
            BuiltRingLayout layout = layouts[k];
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
                double ve = uvs is not null ? _builtEast + uvs[idx].X : vertices[idx].X;
                double vn = uvs is not null ? _builtNorth - uvs[idx].Y : -vertices[idx].Z;
                int o = idx * 4;
                float m = (float)TerrainLodMath.EvaluateMorph(ve - focusEast, vn - focusNorth, c0[o + 3], c1[o + 3]);
                return vertices[idx] + new Vector3(c0[o], c0[o + 1], c0[o + 2]) * m;
            }

            Vector3 MorphedNrm(int idx)
            {
                double ve = uvs is not null ? _builtEast + uvs[idx].X : vertices[idx].X;
                double vn = uvs is not null ? _builtNorth - uvs[idx].Y : -vertices[idx].Z;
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
            return ExtractSample(east, north, v, n, out height, out normal);
        }

        return false;
    }

    private bool ExtractSample(
        double east, double north, Vector3 v, Vector3 n, out double height, out Vector3 normal)
    {
        if (Globe is { } globe)
        {
            var anchor = globe.UnitAt(_builtEast, _builtNorth).Basis;
            var surface = globe.SurfaceAt(east, north);
            var ecefPos = anchor.Origin + anchor.ToEcefVector(SimBridge.ToSim(v));
            height = (ecefPos - surface.Origin).Dot(surface.Up);
            var ecefN = anchor.ToEcefVector(SimBridge.ToSim(n));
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

        _work.Dispose();
    }
}
