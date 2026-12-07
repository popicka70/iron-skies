using System;
using System.Buffers;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Threading;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Camera-centred far terrain for the whole visible horizon.
///
/// One polar grid runs from <see cref="InnerRadiusMeters"/> (under the 10 km near
/// chunks) to the altitude-dependent outer range. Radial spacing grows with
/// distance (≈500 m / 1.5 km / 2.5 km+), while every row shares the same 256
/// angular columns, so the mesh has no ring seams and costs one draw call.
///
/// Heights come from the same source as the near chunks (<see cref="TerrainWorld"/>'s
/// composed map, including streamed tiles, mountain patches and water carving).
/// Sampling is main-thread state, but it is spread over a bounded budget per frame;
/// positions, normals and the <see cref="ArrayMesh"/> are built on one background
/// thread. The steady state allocates nothing per frame; one mesh of ≈1–2 MB is
/// resident and replaced when the focus has moved a kilometre or the range band
/// changed.
///
/// Earth curvature is applied in the terrain shader (relative to the camera), not
/// baked here, so the same mesh stays correct as the camera climbs.
/// </summary>
public sealed partial class FarTerrainLod : Node3D
{
    /// <summary>Inside the 10 km near-chunk disc; hidden overlap plus a skirt.</summary>
    public const double InnerRadiusMeters = 7_000.0;

    public const int AngularSegments = 256;
    public const double MinOuterRadiusMeters = 30_000.0;

    /// <summary>
    /// Hard cap on the far-mesh outer radius. 200 km lets a clear preset render distant
    /// mountains at altitude (spec 0015 remaining work 1); the radial spacing grows with
    /// distance (the outer band always uses <see cref="OuterSpanRows"/> rows), so the mesh
    /// stays ≈1.1 MB at any outer radius (the 150 km mesh was 1.10 MB).
    /// </summary>
    public const double MaxOuterRadiusMeters = 200_000.0;
    internal const double HorizonProbeRadiusMeters = 380_000.0;

    private const double InnerBiasMeters = 8.0;
    private const double GlobeInnerBiasMeters = 16.0;
    private const double InnerBiasEndMeters = 16_000.0;
    private const double InnerSkirtMeters = 40.0;
    private const double MoveThresholdMeters = 1_000.0;
    private const double RangeThresholdMeters = 1_000.0;
    private const int SamplesPerFrame = 2_048;
    private const int FirstSpanStepMeters = 500;
    private const int MidSpanStepMeters = 1_500;
    private const int OuterSpanRows = 32;
    private const int SeaInnerRows = 8;

    private sealed class Job
    {
        public required double East { get; init; }
        public required double North { get; init; }
        public required double Outer { get; init; }
        public required double[] Radii { get; init; }
        public required float[] Heights { get; init; }
        public double SampleMilliseconds { get; set; }
    }

    private sealed class Result
    {
        public required ArrayMesh Mesh { get; init; }
        public ArrayMesh? Sea { get; init; }
        public int GlobeBytes { get; init; }
        public required double East { get; init; }
        public required double North { get; init; }
        public required double Outer { get; init; }
        public required double[] Radii { get; init; }
        public required int Vertices { get; init; }
        public required int Triangles { get; init; }
        public required double SampleMilliseconds { get; init; }
        public required double BuildMilliseconds { get; init; }
    }

    private sealed record GlobeProjection(
        GlobeGeodesy.Frame[] Land, ArrayMesh Sea, Vector2[] Uv, Vector2[]? GeographicUv, int Bytes,
        double Milliseconds, double SeaSubmitMilliseconds) : IDisposable
    {
        public void Dispose() => ArrayPool<GlobeGeodesy.Frame>.Shared.Return(Land);
    }

    private readonly double[] _cos = new double[AngularSegments];
    private readonly double[] _sin = new double[AngularSegments];
    private readonly BlockingCollection<Job> _work = new();
    private readonly ConcurrentQueue<Result> _results = new();
    private readonly List<double> _radiusScratch = new(128);

    private Func<double, double, double> _heightAt = null!;
    internal GlobeRender? Globe { get; init; }
    internal Func<double, double, double, double>? GeographicHeight { get; init; }
    internal MeshInstance3D? GlobeSea { get; set; }
    private MeshInstance3D _node = null!;
    private Thread? _worker;
    private volatile bool _stopping;

    private double _mapHalfExtent;
    private double _focusEast;
    private double _focusNorth;
    private double _outer = 40_000.0;
    private double _builtEast;
    private double _builtNorth;
    private double _builtOuter = double.NaN;
    private double[]? _builtRadii;
    private bool _hasMesh;
    private bool _workerBusy;
    private bool _ready;
    private Job? _activeJob;
    private int _nextRow;
    private long _sampleStarted;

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
        Func<double, double, double> meshHeightAt)
    {
        _mapHalfExtent = mapHalfExtent;
        _heightAt = meshHeightAt;

        for (int j = 0; j < AngularSegments; j++)
        {
            double angle = 2.0 * Math.PI * j / AngularSegments;
            _cos[j] = Math.Cos(angle);
            _sin[j] = Math.Sin(angle);
        }

        _node = new MeshInstance3D
        {
            Name = "FarTerrain",
            MaterialOverride = material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 2_048.0f,
        };
        // Curvature is a per-instance uniform so the near chunks and the legacy
        // base mesh keep the flat-earth projection.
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
    public bool IsPending => _activeJob is not null || _workerBusy;
    public double ResidentMegabytes =>
        (_vertexCount * (sizeof(float) * 6) + _triangleCount * 3 * sizeof(int) + _globeBytes)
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

    /// <summary>Forces the next update to rebuild even at the same focus.</summary>
    public void Invalidate()
    {
        _builtOuter = double.NaN;
    }

    /// <summary>
    /// Builds the mesh for a spawn point synchronously. Called once at spawn, where
    /// a ~20 ms startup cost is acceptable and the first frame already has a horizon.
    /// </summary>
    public void Prewarm(double eastMeters, double northMeters, double outerMeters)
    {
        if (!_ready)
        {
            return;
        }

        DrainResults();
        _activeJob = null;
        _nextRow = 0;
        _focusEast = eastMeters;
        _focusNorth = northMeters;
        _outer = ClampOuter(outerMeters, Globe);

        long prewarmStart = Stopwatch.GetTimestamp();
        Job job = CreateJob();
        // The projection only reads the immutable source origin and polar grid.
        // Overlap it with main-thread DEM sampling, which cannot move off-thread.
        Task<GlobeProjection>? projection = Globe is { } globe
            ? Task.Run(() => ProjectGlobeSurfaces(globe, job))
            : null;
        for (int row = 0; row < job.Radii.Length; row++)
        {
            SampleRow(job, row);
        }

        _lastSampleMilliseconds = ElapsedMilliseconds(_sampleStarted);
        job.SampleMilliseconds = _lastSampleMilliseconds;
        Result result = BuildMesh(job, projection);
        Apply(result);
        double totalMs = ElapsedMilliseconds(prewarmStart);
        GD.Print($"[far] prewarm {result.Vertices} vertices, "
                 + $"{result.Triangles} triangles, outer {result.Outer / 1000.0:0} km, "
                 + $"sample {result.SampleMilliseconds:0.0} ms, "
                 + $"mesh {result.BuildMilliseconds:0.0} ms, "
                 + $"{ResidentMegabytes:0.00} MB, total {totalMs:0.0} ms");
    }

    public override void _Process(double delta)
    {
        if (!_ready)
        {
            return;
        }

        DrainResults();

        if (_activeJob is null && !_workerBusy)
        {
            MaybeStart();
        }

        if (_activeJob is not null)
        {
            SamplePending();
        }
    }

    private void MaybeStart()
    {
        double dx = _focusEast - _builtEast;
        double dn = _focusNorth - _builtNorth;
        bool moved = !_hasMesh || dx * dx + dn * dn
            > MoveThresholdMeters * MoveThresholdMeters;
        bool rangeChanged = double.IsNaN(_builtOuter)
            || Math.Abs(_outer - _builtOuter) > RangeThresholdMeters;
        if (!moved && !rangeChanged)
        {
            return;
        }

        _activeJob = CreateJob();
        _nextRow = 0;
        _sampleStarted = Stopwatch.GetTimestamp();
    }

    private void SamplePending()
    {
        Job job = _activeJob!;
        int columns = AngularSegments;
        int budget = SamplesPerFrame;
        // Stream-stall: sampling is main-thread. Cap it both by the per-frame column
        // count and by the shared per-frame budget (nearest work first), and report the
        // main-thread time so --perf-trace shows the far mesh's share of a slow frame.
        long sampleStart = Stopwatch.GetTimestamp();
        while (budget >= columns && _nextRow < job.Radii.Length)
        {
            if (StreamBudget.RemainingMilliseconds < 0.5)
            {
                break;
            }

            SampleRow(job, _nextRow);
            _nextRow++;
            budget -= columns;
        }

        double sampleMs = ElapsedMilliseconds(sampleStart);
        StreamBudget.Consume(sampleMs);
        PerfTrace.AddFar(sampleMs);

        if (_nextRow < job.Radii.Length)
        {
            return;
        }

        _lastSampleMilliseconds = ElapsedMilliseconds(_sampleStarted);
        job.SampleMilliseconds = _lastSampleMilliseconds;
        _activeJob = null;
        _workerBusy = true;
        try
        {
            _work.Add(job);
        }
        catch (InvalidOperationException)
        {
            // Shutting down.
            _workerBusy = false;
        }
    }

    private Job CreateJob()
    {
        _radiusScratch.Clear();
        double outer = ClampOuter(_outer, Globe);
        AddSpan(InnerRadiusMeters, Math.Min(25_000.0, outer), FirstSpanStepMeters);
        if (outer > 25_000.0)
        {
            AddSpan(25_000.0, Math.Min(60_000.0, outer), MidSpanStepMeters);
        }

        if (outer > 60_000.0)
        {
            double step = Math.Max(2_500.0, (outer - 60_000.0) / OuterSpanRows);
            AddSpan(60_000.0, outer, step);
        }

        if (_radiusScratch.Count == 0 || outer - _radiusScratch[^1] > 1e-6)
        {
            _radiusScratch.Add(outer);
        }

        double[] radii = _radiusScratch.ToArray();
        var heights = new float[radii.Length * AngularSegments];
        _sampleStarted = Stopwatch.GetTimestamp();
        return new Job
        {
            East = _focusEast,
            North = _focusNorth,
            Outer = outer,
            Radii = radii,
            Heights = heights,
        };
    }

    /// <summary>Adds radii from <paramref name="from"/> (inclusive) to <paramref name="to"/>.</summary>
    private void AddSpan(double from, double to, double step)
    {
        if (to <= from)
        {
            return;
        }

        int intervals = Math.Max(1, (int)Math.Ceiling((to - from) / step));
        int start = _radiusScratch.Count == 0 ? 0 : 1;
        for (int i = start; i <= intervals; i++)
        {
            _radiusScratch.Add(from + (to - from) * i / intervals);
        }
    }

    private void SampleRow(Job job, int row)
    {
        double radius = job.Radii[row];
        int columns = AngularSegments;
        int offset = row * columns;
        for (int j = 0; j < columns; j++)
        {
            double east = job.East + radius * _cos[j];
            double north = job.North + radius * _sin[j];
            job.Heights[offset + j] = GeographicHeight is { } geographic
                ? (float)geographic(east, north, radius)
                : Math.Abs(east) > _mapHalfExtent || Math.Abs(north) > _mapHalfExtent
                    ? -10.0f
                    : (float)_heightAt(east, north);
        }
    }

    private void DrainResults()
    {
        while (_results.TryDequeue(out Result? result))
        {
            _workerBusy = false;
            Apply(result);
        }
    }

    private void Apply(Result result)
    {
        _node.Mesh = result.Mesh;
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
        _builtOuter = result.Outer;
        _builtRadii = result.Radii;
        _hasMesh = true;
        _vertexCount = result.Vertices;
        _triangleCount = result.Triangles;
        _globeBytes = result.GlobeBytes;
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
        int ringOffset = seaGrid.Length - grid.Length;
        int matched = 0;
        for (int i = AngularSegments; i < grid.Length; i++)
            if (grid[i] == seaGrid[ringOffset + i])
                matched++;

        double max = 0, sum = 0, highest = double.NegativeInfinity;
        int count = 0, expected = 0;
        for (int i = AngularSegments; i < grid.Length; i += 16)
        {
            if (grid[i].LengthSquared() > 9_001f * 9_001f)
                break;
            expected++;
            if (nearHeight(_builtEast + grid[i].X, _builtNorth - grid[i].Y) is not float y)
                continue;
            float separation = (_node.GlobalTransform * land[i]).Y - y;
            max = Math.Max(max, Math.Abs(separation));
            sum += Math.Abs(separation);
            highest = Math.Max(highest, separation);
            count++;
        }
        GD.Print(FormattableString.Invariant(
            $"[globe-terrain-check] far land/sea shared grid samples={matched}/{grid.Length - AngularSegments}; near/far overlap absolute max/mean={max * 1000:F3}/{sum / count * 1000:F3}mm maxSigned={highest * 1000:F3}mm (n={count}/{expected})"));
        return matched == grid.Length - AngularSegments && count == expected && count > 0;
    }

    private void WorkerLoop()
    {
        while (!_stopping)
        {
            Job job;
            try
            {
                job = _work.Take();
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
                _results.Enqueue(BuildMesh(job));
            }
            catch (Exception error)
            {
                GD.PushError($"Far terrain mesh build failed: {error}");
            }
        }
    }

    private Result BuildMesh(Job job, Task<GlobeProjection>? prewarmProjection = null)
    {
        long start = Stopwatch.GetTimestamp();
        int rows = job.Radii.Length;
        int columns = AngularSegments;
        int vertexRows = rows + 1; // row 0 is the downward skirt
        int vertexCount = vertexRows * columns;
        int quadRows = vertexRows - 1;
        int indexCount = quadRows * columns * 6;

        var vertices = new Vector3[vertexCount];
        var normals = new Vector3[vertexCount];
        var indices = new int[indexCount];

        // Height of a grid row after the inner bias (the skirt gets its own lift).
        // Exact globe chunks lack the flat path's shallow curvature ramp in the overlap.
        double innerBias = Globe is null ? InnerBiasMeters : GlobeInnerBiasMeters;
        double BiasAt(double radius)
        {
            double t = Math.Clamp(
                (radius - InnerRadiusMeters) / (InnerBiasEndMeters - InnerRadiusMeters),
                0.0, 1.0);
            t = t * t * (3.0 - 2.0 * t);
            return innerBias * (1.0 - t);
        }

        double innerRadius = job.Radii[0];
        double skirtBias = BiasAt(innerRadius);
        for (int column = 0; column < columns; column++)
        {
            // Skirt row: the first real row dropped below the near-chunk overlap.
            double height = job.Heights[column] - skirtBias - InnerSkirtMeters;
            vertices[column] = new Vector3(
                (float)(job.East + innerRadius * _cos[column]), (float)height,
                (float)-(job.North + innerRadius * _sin[column]));
        }

        for (int row = 0; row < rows; row++)
        {
            double radius = job.Radii[row];
            double bias = BiasAt(radius);
            int vertexRow = row + 1;
            for (int column = 0; column < columns; column++)
            {
                int vertexIndex = vertexRow * columns + column;
                vertices[vertexIndex] = new Vector3(
                    (float)(job.East + radius * _cos[column]),
                    (float)(job.Heights[row * columns + column] - bias),
                    (float)-(job.North + radius * _sin[column]));
            }
        }

        // Normals from the polar height field, central differences in radius and
        // angle. Shared rows mean the rings cannot develop a lighting seam.
        double radialStepFirst = rows > 1 ? job.Radii[1] - job.Radii[0] : 1.0;
        double radialStepLast = rows > 1
            ? job.Radii[rows - 1] - job.Radii[rows - 2] : 1.0;
        for (int row = 0; row < rows; row++)
        {
            double radius = job.Radii[row];
            double dr = row == 0 ? radialStepFirst
                : row == rows - 1 ? radialStepLast
                : job.Radii[row + 1] - job.Radii[row - 1];
            double arc = 2.0 * radius * 2.0 * Math.PI / columns;
            int vertexRow = row + 1;
            for (int column = 0; column < columns; column++)
            {
                double dhdr = row == 0
                    ? (job.Heights[columns + column] - job.Heights[column]) / dr
                    : row == rows - 1
                        ? (job.Heights[row * columns + column]
                           - job.Heights[(row - 1) * columns + column]) / dr
                        : (job.Heights[(row + 1) * columns + column]
                           - job.Heights[(row - 1) * columns + column]) / dr;
                int next = (column + 1) % columns;
                int previous = (column + columns - 1) % columns;
                double dhdt = (job.Heights[row * columns + next]
                               - job.Heights[row * columns + previous]) / arc;
                double gradientEast = dhdr * _cos[column] - dhdt * _sin[column];
                double gradientNorth = dhdr * _sin[column] + dhdt * _cos[column];
                normals[vertexRow * columns + column] =
                    new Vector3((float)-gradientEast, 1.0f, (float)gradientNorth)
                        .Normalized();
            }
        }

        for (int column = 0; column < columns; column++)
        {
            normals[column] = normals[columns + column];
        }

        int index = 0;
        for (int row = 0; row < quadRows; row++)
        {
            int inner = row * columns;
            int outer = (row + 1) * columns;
            for (int column = 0; column < columns; column++)
            {
                int next = (column + 1) % columns;
                int a = inner + column;
                int b = inner + next;
                int c = outer + column;
                int d = outer + next;
                // Clockwise from above (Godot front face). Unlike the east/north
                // grid, the radial axis here is the second edge, so a,c,b would
                // face down and the lighting would invert.
                indices[index++] = a;
                indices[index++] = b;
                indices[index++] = c;
                indices[index++] = b;
                indices[index++] = d;
                indices[index++] = c;
            }
        }

        double geometryMs = ElapsedMilliseconds(start);
        double projectionMs = 0, projectionWaitMs = 0, seaSubmitMs = 0, globeGeometryMs = 0;
        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        ArrayMesh? sea = null;
        int globeBytes = 0;
        if (Globe is { } globe)
        {
            long waitStart = Stopwatch.GetTimestamp();
            using GlobeProjection projection = prewarmProjection is null
                ? ProjectGlobeSurfaces(globe, job)
                : prewarmProjection.GetAwaiter().GetResult();
            projectionWaitMs = ElapsedMilliseconds(waitStart);
            projectionMs = projection.Milliseconds;
            var gridUv = new Vector2[vertexCount];
            long geometryStart = Stopwatch.GetTimestamp();
            ProjectGlobeLand(projection, vertices, normals, gridUv);
            globeGeometryMs = ElapsedMilliseconds(geometryStart);
            sea = projection.Sea;
            seaSubmitMs = projection.SeaSubmitMilliseconds;
            arrays[(int)Mesh.ArrayType.TexUV] = gridUv;
            globeBytes = projection.Bytes + gridUv.Length * 2 * sizeof(float);
            if (projection.GeographicUv is { } geographic)
            {
                arrays[(int)Mesh.ArrayType.TexUV2] = geographic;
                globeBytes += geographic.Length * 2 * sizeof(float);
            }
        }
        arrays[(int)Mesh.ArrayType.Vertex] = vertices;
        arrays[(int)Mesh.ArrayType.Normal] = normals;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        double buildMs = ElapsedMilliseconds(start);
        if (PerfTrace.GlobeStages)
            GD.Print(FormattableString.Invariant(
                $"[globe-stages] far geometry={geometryMs + globeGeometryMs:F3} projection={projectionMs:F3} projection wait={projectionWaitMs:F3} land submit={buildMs - geometryMs - globeGeometryMs - projectionWaitMs:F3} sea submit={seaSubmitMs:F3} ms"));
        return new Result
        {
            Mesh = mesh,
            Sea = sea,
            GlobeBytes = globeBytes,
            East = job.East,
            North = job.North,
            Outer = job.Outer,
            Radii = job.Radii,
            Vertices = vertexCount,
            Triangles = indexCount / 3,
            SampleMilliseconds = job.SampleMilliseconds,
            BuildMilliseconds = buildMs,
        };
    }

    private GlobeProjection ProjectGlobeSurfaces(GlobeRender globe, Job job)
    {
        long start = Stopwatch.GetTimestamp();
        const int columns = AngularSegments;
        int rows = SeaInnerRows + job.Radii.Length;
        var frame = globe.UnitAt(job.East, job.North).Basis;
        var centre = globe.SurfaceAt(job.East, job.North);
        var sea = new Vector3[rows * columns];
        var uv = new Vector2[sea.Length];
        var geographic = GeographicHeight is null ? null : new Vector2[(job.Radii.Length + 1) * columns];
        var indices = new int[(rows - 1) * columns * 6];
        var land = ArrayPool<GlobeGeodesy.Frame>.Shared.Rent(job.Radii.Length * columns);
        bool complete = false;
        try
        {
            Parallel.For(0, rows, new ParallelOptions { MaxDegreeOfParallelism = 4 }, row =>
            {
                double radius = SeaRadius(job, row);
                int offset = row * columns;
                for (int col = 0; col < columns; col++)
                {
                    int i = offset + col;
                    double east = radius * _cos[col], north = radius * _sin[col];
                    Vector2 lonLat = default;
                    var surface = row == 0 ? centre : geographic is null
                        ? globe.SurfaceAt(job.East + east, job.North + north)
                        : globe.SurfaceAt(job.East + east, job.North + north, out lonLat);
                    var origin = frame.ToLocal(surface.Origin);
                    var up = frame.ToLocalVector(surface.Up);
                    sea[i] = SimBridge.ToGodot(origin + up * 0.3);
                    uv[i] = new Vector2((float)east, (float)-north);
                    if (row >= SeaInnerRows)
                    {
                        land[i - SeaInnerRows * columns] = new GlobeGeodesy.Frame(
                            origin, frame.ToLocalVector(surface.East), frame.ToLocalVector(surface.North), up);
                        if (geographic is not null)
                        {
                            geographic[i - (SeaInnerRows - 1) * columns] = lonLat;
                            if (row == SeaInnerRows)
                                geographic[col] = lonLat;
                        }
                    }
                    if (row == rows - 1) continue;
                    int next = offset + (col + 1) % columns;
                    int j = i * 6;
                    indices[j] = i;
                    indices[j + 1] = next;
                    indices[j + 2] = i + columns;
                    indices[j + 3] = next;
                    indices[j + 4] = next + columns;
                    indices[j + 5] = i + columns;
                }
            });
            double projectionMs = ElapsedMilliseconds(start);
            long submitStart = Stopwatch.GetTimestamp();
            using var arrays = new Godot.Collections.Array();
            arrays.Resize((int)Mesh.ArrayType.Max);
            arrays[(int)Mesh.ArrayType.Vertex] = sea;
            arrays[(int)Mesh.ArrayType.TexUV] = uv;
            arrays[(int)Mesh.ArrayType.Index] = indices;
            var mesh = new ArrayMesh();
            mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
            int bytes = sea.Length * 5 * sizeof(float) + indices.Length * sizeof(int);
            var projection = new GlobeProjection(land, mesh, uv, geographic, bytes,
                projectionMs, ElapsedMilliseconds(submitStart));
            complete = true;
            return projection;
        }
        finally
        {
            if (!complete)
                ArrayPool<GlobeGeodesy.Frame>.Shared.Return(land);
        }
    }

    private static double SeaRadius(Job job, int row) => row < SeaInnerRows
        ? job.Radii[0] * row / SeaInnerRows : job.Radii[row - SeaInnerRows];

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static void ProjectGlobeLand(GlobeProjection projection,
        Vector3[] land, Vector3[] normals, Vector2[] landUv)
    {
        const int columns = AngularSegments;
        for (int i = columns; i < land.Length; i++)
        {
            ref readonly var surface = ref projection.Land[i - columns];
            land[i] = SimBridge.ToGodot(surface.Origin + surface.Up * land[i].Y);
            Vector3 normal = normals[i];
            normals[i] = SimBridge.ToGodot(
                surface.East * normal.X + surface.North * -normal.Z + surface.Up * normal.Y);
            landUv[i] = projection.Uv[i + (SeaInnerRows - 1) * columns];
            if (i < 2 * columns)
            {
                int skirt = i - columns;
                landUv[skirt] = landUv[i];
                land[skirt] = SimBridge.ToGodot(surface.Origin + surface.Up * land[skirt].Y);
                normals[skirt] = normals[i];
            }
        }
    }

    private static double ElapsedMilliseconds(long startTimestamp) =>
        (Stopwatch.GetTimestamp() - startTimestamp) * 1000.0 / Stopwatch.Frequency;

    /// <summary>
    /// Samples the rendered polar mesh triangle at absolute ENU (east, north), returning
    /// orthometric height and ENU normal (Godot Y-up). Used only by TerrainLodCapture.
    /// </summary>
    internal bool SampleRenderedSurface(double east, double north, out double height, out Vector3 normal)
    {
        height = 0.0;
        normal = Vector3.Up;
        if (_node?.Mesh is not ArrayMesh mesh || _builtRadii is not { Length: >= 2 } radii)
            return false;

        double de = east - _builtEast;
        double dn = north - _builtNorth;
        double r = Math.Sqrt(de * de + dn * dn);
        if (r < radii[0] || r > radii[^1])
            return false;

        int row = Array.BinarySearch(radii, r);
        if (row < 0)
            row = Math.Clamp(~row - 1, 0, radii.Length - 2);
        else
            row = Math.Min(row, radii.Length - 2);

        double angle = Math.Atan2(dn, de);
        if (angle < 0.0) angle += 2.0 * Math.PI;
        int col = (int)Math.Floor(angle / (2.0 * Math.PI) * AngularSegments) % AngularSegments;
        int nextCol = (col + 1) % AngularSegments;

        using var arrays = mesh.SurfaceGetArrays(0);
        var vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
        var normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
        Vector2[]? uvs = Globe is not null ? arrays[(int)Mesh.ArrayType.TexUV].AsVector2Array() : null;

        int inner = (row + 1) * AngularSegments;
        int outer = (row + 2) * AngularSegments;
        int a = inner + col;
        int b = inner + nextCol;
        int c = outer + col;
        int d = outer + nextCol;

        Vector2 p = Globe is not null
            ? new Vector2((float)de, (float)-dn)
            : new Vector2((float)east, (float)-north);

        Vector2 Pos2D(int idx) => uvs is not null ? uvs[idx] : new Vector2(vertices[idx].X, vertices[idx].Z);

        if (!TryBarycentric(Pos2D(a), Pos2D(b), Pos2D(c), p, out float wA, out float wB, out float wC))
        {
            if (!TryBarycentric(Pos2D(b), Pos2D(d), Pos2D(c), p, out float wb, out float wd, out float wc))
                return false;
            return ExtractSample(east, north,
                vertices[b] * wb + vertices[d] * wd + vertices[c] * wc,
                (normals[b] * wb + normals[d] * wd + normals[c] * wc).Normalized(),
                out height, out normal);
        }

        return ExtractSample(east, north,
            vertices[a] * wA + vertices[b] * wB + vertices[c] * wC,
            (normals[a] * wA + normals[b] * wB + normals[c] * wC).Normalized(),
            out height, out normal);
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

    private static bool TryBarycentric(
        Vector2 a, Vector2 b, Vector2 c, Vector2 p, out float wA, out float wB, out float wC)
    {
        Vector2 ab = b - a, ac = c - a, ap = p - a;
        float denom = ab.Cross(ac);
        if (Math.Abs(denom) < 1e-8f)
        {
            wA = wB = wC = 0f;
            return false;
        }
        wB = ap.Cross(ac) / denom;
        wC = ab.Cross(ap) / denom;
        wA = 1.0f - wB - wC;
        return wA >= -1e-3f && wB >= -1e-3f && wC >= -1e-3f;
    }

    public void Shutdown()
    {
        if (_stopping)
        {
            return;
        }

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
