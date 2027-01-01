using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game.World;

/// <summary>Render the water-tile neighbourhood in the same frame as the terrain.</summary>
internal sealed partial class WaterwayStreamer : Node3D
{
    internal GlobeRender? Globe { get; init; }
    internal bool IsPending => _read is not null || _build is not null || _pendingCommit is not null;
    private int _radius;
    private bool _fadeToMask;
    private const int BankBin = 128;
    private const int BankBins = WaterwayData.TileSize / BankBin;
    private const int HeightCell = 100;
    private const int HeightCells = WaterwayData.TileSize / HeightCell;
    // Slice dense urban river tiles (e.g. Thames) into compact chunks uploaded 1 per frame
    // so main-thread ArrayMesh marshaling stays <= 1 ms instead of stalling 4-5 ms.
    private const int WaterChunkMaxTriangles = 6_000;
    private const int QuayChunkMaxEdges = 600; // 600 * 30 = 18,000 verts per chunk
    private readonly Dictionary<Vector2I, Node3D> _meshes = new();
    private readonly HashSet<Vector2I> _failed = new();
    private readonly List<Vector2I> _remove = new();
    private WaterwayData _data = null!;
    private ShaderMaterial _material = null!;
    private StandardMaterial3D? _quayMaterial;
    private Vector2I _focus;
    private bool _hasFocus;
    private Task<WaterwayData.Tile?>? _read;
    private Vector2I _reading;
    // Stream-stall: the heavy per-tile shading-array computation runs on a worker
    // thread (it was 20-72 ms of synchronous main-thread work per tile, the dominant
    // startup stall). Only sliced ArrayMesh/node creation stays on the main thread.
    private Task<TileMesh>? _build;
    private Vector2I _building;
    private PendingCommit? _pendingCommit;
    private int _deferredFrames;

    [ThreadStatic]
    private static WorkerScratch? t_scratch;

    private sealed class WorkerScratch
    {
        public readonly Dictionary<long, int> EdgeUse = new(16_384);
        public readonly HashSet<long> Engineered = new(4_096);
        public readonly HashSet<long> Natural = new(4_096);
        public readonly List<int> BankA = new(4_096);
        public readonly List<int> BankB = new(4_096);
        public readonly int[] BinCounts = new int[BankBins * BankBins];
        public readonly int[] BinOffsets = new int[BankBins * BankBins + 1];
        public readonly int[] BinCursor = new int[BankBins * BankBins];
        public int[] BinEntries = new int[16_384];
        public readonly float[] Height = new float[HeightCells * HeightCells];
        public readonly int[] Counts = new int[HeightCells * HeightCells];
        public readonly bool[] Filled = new bool[HeightCells * HeightCells];
        public readonly float[] WidthGrid = new float[HeightCells * HeightCells];
        public readonly int[] WidthCounts = new int[HeightCells * HeightCells];
        public readonly bool[] WidthFilled = new bool[HeightCells * HeightCells];
        public readonly float[] FillNext = new float[HeightCells * HeightCells];
        public readonly bool[] FillNextFilled = new bool[HeightCells * HeightCells];
        public readonly float[] BlurTemp = new float[HeightCells * HeightCells];
        public byte[] BankFlags = Array.Empty<byte>();
        public int[] RemapSlot = Array.Empty<int>();
        public int[] RemapStamp = Array.Empty<int>();
        public int RemapEpoch;
    }

    private sealed class PendingCommit
    {
        public required Vector2I Key { get; init; }
        public required Node3D Container { get; init; }
        public required WaterChunk[] WaterChunks { get; init; }
        public required QuayMesh[]? QuayChunks { get; init; }
        public int NextWaterChunk;
        public int NextQuayChunk;
    }

    private sealed class WaterChunk
    {
        public required Vector3[] Vertices { get; init; }
        public required Vector3[] Normals { get; init; }
        public required Vector2[] Uv { get; init; }
        public required Vector2[] Uv2 { get; init; }
        public required int[] Indices { get; init; }
        public required float[] BankDistances { get; init; }
        public float[]? Grid { get; init; }
    }

    /// <summary>The computed render chunks for one water tile (main-thread-independent).</summary>
    private sealed class TileMesh
    {
        public required WaterChunk[] WaterChunks { get; init; }
        public QuayMesh[]? Quays { get; init; }
    }

    private sealed record QuayMesh(Vector3[] Vertices, Vector3[] Normals, Color[] Colours);

    internal void Build(WaterwayData data, ShaderMaterial material, bool fadeToMask)
    {
        _data = data;
        _material = material;
        if (Globe is not null)
            _material.SetShaderParameter("globe_source", true);
        _fadeToMask = fadeToMask;
        _radius = fadeToMask ? 1 : 2;
        SetProcess(false);
    }

    internal void SetFocus(double east, double north)
    {
        Vector2I focus = WaterwayData.Key(east, north);
        if (_hasFocus && focus == _focus)
            return;
        _hasFocus = true;
        _focus = focus;
        _remove.Clear();
        foreach (Vector2I key in _meshes.Keys)
            if (!InKeepRange(key))
                _remove.Add(key);
        foreach (Vector2I key in _remove)
        {
            Node3D node = _meshes[key];
            if (node is GeometryInstance3D rootGi)
                MeshRelease.ReleaseOwnedGeometry(rootGi);
            foreach (Node child in node.GetChildren())
                if (child is GeometryInstance3D childGi)
                    MeshRelease.ReleaseOwnedGeometry(childGi);
            node.QueueFree();
            _meshes.Remove(key);
        }
        if (_pendingCommit is { } pending && !InKeepRange(pending.Key))
            _pendingCommit = null;
        SetProcess(true);
    }

    internal void Prewarm(double east, double north)
    {
        if (DisplayServer.GetName() == "headless")
            return;
        SetFocus(east, north);
        int prewarmRadius = Math.Min(_radius, 1);
        for (int ring = 0; ring <= prewarmRadius; ring++)
        for (int y = -ring; y <= ring; y++)
        for (int x = -ring; x <= ring; x++)
        {
            Vector2I key = _focus + new Vector2I(x, y);
            if (!_data.Contains(key) || _meshes.ContainsKey(key) || _failed.Contains(key))
                continue;
            WaterwayData.Tile? tile = _data.Get(key);
            if (tile is null)
            {
                _failed.Add(key);
                continue;
            }
            TileMesh mesh = ComputeTileMesh(tile, _data.ReadQuays(key, tile.Vertices.Length), key);
            CreateNode(key, mesh);
        }
    }

    private bool InRange(Vector2I key) =>
        System.Math.Abs(key.X - _focus.X) <= _radius && System.Math.Abs(key.Y - _focus.Y) <= _radius;

    // 1-tile eviction hysteresis prevents circling over an 8 km boundary from freeing and
    // rebuilding dense urban river tiles (e.g. Thames) every 20 seconds.
    private bool InKeepRange(Vector2I key) =>
        System.Math.Abs(key.X - _focus.X) <= _radius + 1 && System.Math.Abs(key.Y - _focus.Y) <= _radius + 1;

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("water");
        if (_pendingCommit is { } pending)
        {
            if (!InKeepRange(pending.Key) || !GodotObject.IsInstanceValid(pending.Container) || !_meshes.ContainsKey(pending.Key))
            {
                _pendingCommit = null;
                _deferredFrames = 0;
            }
            else if (StreamBudget.IsRebaseSuppressed
                || (StreamBudget.RemainingMilliseconds <= 0.25 && _deferredFrames < 4))
            {
                _deferredFrames++;
                return;
            }
            else
            {
                _deferredFrames = 0;
                long stepStart = System.Diagnostics.Stopwatch.GetTimestamp();
                if (pending.NextWaterChunk < pending.WaterChunks.Length)
                {
                    int idx = pending.NextWaterChunk++;
                    CreateWaterChunkChild(pending.Container, pending.WaterChunks[idx], idx);
                }
                else if (pending.QuayChunks is { } quays && pending.NextQuayChunk < quays.Length)
                {
                    int idx = pending.NextQuayChunk++;
                    CreateQuayChild(pending.Container, quays[idx], idx);
                }

                if (pending.NextWaterChunk >= pending.WaterChunks.Length
                    && (pending.QuayChunks is null || pending.NextQuayChunk >= pending.QuayChunks.Length))
                {
                    _pendingCommit = null;
                }

                double stepMs = (System.Diagnostics.Stopwatch.GetTimestamp() - stepStart)
                    * 1000.0 / System.Diagnostics.Stopwatch.Frequency;
                StreamBudget.Consume(stepMs);
                PerfTrace.AddWater(stepMs);
                return;
            }
        }

        // Stream-stall: apply a finished worker build one chunk per frame so dense
        // urban river tiles never stall the main thread for 4-5 ms in one AddSurface call.
        if (_build is not null)
        {
            if (!_build.IsCompleted)
                return;

            if (StreamBudget.IsRebaseSuppressed
                || (StreamBudget.RemainingMilliseconds <= 0.25 && _deferredFrames < 4))
            {
                _deferredFrames++;
                return;
            }
            _deferredFrames = 0;

            long createStart = System.Diagnostics.Stopwatch.GetTimestamp();
            TileMesh mesh = _build.GetAwaiter().GetResult();
            _build = null;
            if (InKeepRange(_building) && !_meshes.ContainsKey(_building))
            {
                Node3D container = CreateWaterContainer(_building);
                if (mesh.WaterChunks.Length > 0)
                {
                    CreateWaterChunkChild(container, mesh.WaterChunks[0], 0);
                }
                bool moreWater = mesh.WaterChunks.Length > 1;
                bool hasQuays = mesh.Quays is { Length: > 0 };
                if (moreWater || hasQuays)
                {
                    _pendingCommit = new PendingCommit
                    {
                        Key = _building,
                        Container = container,
                        WaterChunks = mesh.WaterChunks,
                        QuayChunks = mesh.Quays,
                        NextWaterChunk = Math.Min(1, mesh.WaterChunks.Length),
                        NextQuayChunk = 0,
                    };
                }
            }
            double createMs = (System.Diagnostics.Stopwatch.GetTimestamp() - createStart)
                * 1000.0 / System.Diagnostics.Stopwatch.Frequency;
            StreamBudget.Consume(createMs);
            PerfTrace.AddWater(createMs);
        }

        if (_read is not null)
        {
            if (!_read.IsCompleted)
                return;

            WaterwayData.Tile? tile = _read.GetAwaiter().GetResult();
            _read = null;
            if (tile is null)
                _failed.Add(_reading);
            else if (InRange(_reading))
            {
                // Hand the heavy shading-array computation to a worker thread.
                _building = _reading;
                Vector2I key = _building;
                _build = Task.Run(() => ComputeTileMesh(tile, _data.ReadQuays(key, tile.Vertices.Length), key));
            }

            // A failed or out-of-range tile must not stop the queue: fall through
            // and pick the next tile this frame (the original behaviour).
            if (_build is not null)
                return;
        }

        for (int ring = 0; ring <= _radius; ring++)
        for (int y = -ring; y <= ring; y++)
        for (int x = -ring; x <= ring; x++)
        {
            Vector2I key = _focus + new Vector2I(x, y);
            if (!_data.Contains(key) || _meshes.ContainsKey(key) || _failed.Contains(key))
                continue;
            _reading = key;
            WaterwayData data = _data;
            _read = Task.Run(() => data.Get(key));
            return;
        }
        if (!IsPending)
            SetProcess(false);
    }

    /// <summary>
    /// Builds the render mesh with the bank distance and flow derived from the
    /// water triangles, and sliced wall meshes for classified quay edges.
    /// </summary>
    private TileMesh ComputeTileMesh(WaterwayData.Tile tile, int[] quays, Vector2I key)
    {
        Vector3[] vertices = tile.Vertices;
        int[] indices = tile.Indices;
        int triangleCount = indices.Length / 3;

        WorkerScratch scratch = t_scratch ??= new WorkerScratch();
        Dictionary<long, int> edgeUse = scratch.EdgeUse;
        edgeUse.Clear();
        edgeUse.EnsureCapacity(indices.Length);
        for (int i = 0; i < indices.Length; i += 3)
        {
            AddEdge(indices[i], indices[i + 1]);
            AddEdge(indices[i + 1], indices[i + 2]);
            AddEdge(indices[i + 2], indices[i]);
        }

        HashSet<long> engineered = scratch.Engineered;
        engineered.Clear();
        for (int i = 0; i < quays.Length; i += 2)
            engineered.Add(EdgeKey(quays[i], quays[i + 1]));
        HashSet<long> natural = scratch.Natural;
        natural.Clear();
        List<int> bankA = scratch.BankA;
        List<int> bankB = scratch.BankB;
        bankA.Clear();
        bankB.Clear();
        int[] binCounts = scratch.BinCounts;
        Array.Clear(binCounts);
        int totalBinEntries = 0;
        foreach ((long packed, int uses) in edgeUse)
        {
            if (uses != 1)
                continue;
            int a = (int)(packed >> 32);
            int b = (int)(packed & 0xFFFFFFFF);
            if (OnTileBorder(vertices[a], vertices[b]))
                continue;
            if (!engineered.Contains(packed))
                natural.Add(packed);
            bankA.Add(a);
            bankB.Add(b);
            Vector3 pa = vertices[a], pb = vertices[b];
            float e0 = Mathf.Min(pa.X, pb.X), e1 = Mathf.Max(pa.X, pb.X);
            float n0 = Mathf.Min(-pa.Z, -pb.Z), n1 = Mathf.Max(-pa.Z, -pb.Z);
            int x0 = Math.Clamp((int)(e0 / BankBin), 0, BankBins - 1);
            int x1 = Math.Clamp((int)(e1 / BankBin), 0, BankBins - 1);
            int y0 = Math.Clamp((int)(n0 / BankBin), 0, BankBins - 1);
            int y1 = Math.Clamp((int)(n1 / BankBin), 0, BankBins - 1);
            for (int y = y0; y <= y1; y++)
            for (int x = x0; x <= x1; x++)
            {
                binCounts[y * BankBins + x]++;
                totalBinEntries++;
            }
        }

        int[] binOffsets = scratch.BinOffsets;
        int[] binCursor = scratch.BinCursor;
        int runningOffset = 0;
        for (int bIdx = 0; bIdx < binCounts.Length; bIdx++)
        {
            binOffsets[bIdx] = runningOffset;
            binCursor[bIdx] = runningOffset;
            runningOffset += binCounts[bIdx];
        }
        binOffsets[binCounts.Length] = runningOffset;
        if (scratch.BinEntries.Length < totalBinEntries)
        {
            scratch.BinEntries = new int[Math.Max(totalBinEntries, scratch.BinEntries.Length * 2)];
        }
        int[] binEntries = scratch.BinEntries;
        for (int edge = 0; edge < bankA.Count; edge++)
        {
            Vector3 pa = vertices[bankA[edge]], pb = vertices[bankB[edge]];
            float e0 = Mathf.Min(pa.X, pb.X), e1 = Mathf.Max(pa.X, pb.X);
            float n0 = Mathf.Min(-pa.Z, -pb.Z), n1 = Mathf.Max(-pa.Z, -pb.Z);
            int x0 = Math.Clamp((int)(e0 / BankBin), 0, BankBins - 1);
            int x1 = Math.Clamp((int)(e1 / BankBin), 0, BankBins - 1);
            int y0 = Math.Clamp((int)(n0 / BankBin), 0, BankBins - 1);
            int y1 = Math.Clamp((int)(n1 / BankBin), 0, BankBins - 1);
            for (int y = y0; y <= y1; y++)
            for (int x = x0; x <= x1; x++)
                binEntries[binCursor[y * BankBins + x]++] = edge;
        }

        // Height field on a 100 m grid: the surface heights encode the downhill
        // profile, so the gradient gives the flow direction and a rough speed.
        float[] height = scratch.Height;
        int[] counts = scratch.Counts;
        bool[] filled = scratch.Filled;
        Array.Clear(height);
        Array.Clear(counts);
        Array.Clear(filled);
        for (int i = 0; i < vertices.Length; i++)
        {
            Vector3 p = vertices[i];
            int x = Math.Clamp((int)(p.X / HeightCell), 0, HeightCells - 1);
            int y = Math.Clamp((int)(-p.Z / HeightCell), 0, HeightCells - 1);
            int cell = y * HeightCells + x;
            height[cell] += p.Y;
            counts[cell]++;
            filled[cell] = true;
        }
        for (int i = 0; i < height.Length; i++)
            if (filled[i])
                height[i] /= counts[i];
        FillHeightGaps(height, filled, scratch.FillNext, scratch.FillNextFilled);

        // Per-triangle shading attributes. Width is averaged over a few hundred
        // metres afterwards: a raw per-triangle distance to the bank steps at every
        // large triangle and reads as facets on a broad river.
        float[] widthGrid = scratch.WidthGrid;
        int[] widthCounts = scratch.WidthCounts;
        bool[] widthFilled = scratch.WidthFilled;
        Array.Clear(widthGrid);
        Array.Clear(widthCounts);
        Array.Clear(widthFilled);
        for (int t = 0; t < triangleCount; t++)
        {
            int ia = indices[t * 3], ib = indices[t * 3 + 1], ic = indices[t * 3 + 2];
            Vector3 a = vertices[ia], b = vertices[ib], c = vertices[ic];
            float east = (a.X + b.X + c.X) / 3.0f;
            float north = -(a.Z + b.Z + c.Z) / 3.0f;
            NearestBank(east, north, vertices, bankA, bankB, binOffsets, binEntries,
                out float bankDistance);
            int x = Math.Clamp((int)(east / HeightCell), 0, HeightCells - 1);
            int y = Math.Clamp((int)(north / HeightCell), 0, HeightCells - 1);
            int cell = y * HeightCells + x;
            widthGrid[cell] += Mathf.Clamp(bankDistance * 2.0f, 1.0f, 4000.0f);
            widthCounts[cell]++;
            widthFilled[cell] = true;
        }
        for (int i = 0; i < widthGrid.Length; i++)
            if (widthFilled[i])
                widthGrid[i] /= widthCounts[i];
        FillHeightGaps(widthGrid, widthFilled, scratch.FillNext, scratch.FillNextFilled);
        BoxBlur(widthGrid, scratch.BlurTemp, radius: 2, passes: 3);

        if (scratch.BankFlags.Length < triangleCount)
            scratch.BankFlags = new byte[Math.Max(triangleCount, scratch.BankFlags.Length * 2)];
        byte[] bankFlags = scratch.BankFlags;
        int extra = 0;
        for (int t = 0; t < triangleCount; t++)
        {
            int i = t * 3;
            byte flags = 0;
            for (int e = 0; e < 3; e++)
                if (natural.Contains(EdgeKey(indices[i + e], indices[i + (e + 1) % 3])))
                    flags |= (byte)(1 << e);
            bankFlags[t] = flags;
            if (flags != 0)
                extra += 3;
        }

        var renderVertices = new Vector3[vertices.Length + extra];
        Array.Copy(vertices, renderVertices, vertices.Length);
        var renderIndices = (int[])indices.Clone();
        var outNormals = new Vector3[renderVertices.Length];
        Array.Fill(outNormals, Vector3.Up);
        var outUv = new Vector2[renderVertices.Length];
        var outUv2 = new Vector2[renderVertices.Length];
        var bankDistances = new float[renderVertices.Length * 3];
        Array.Fill(bankDistances, 16.0f);
        for (int i = 0; i < vertices.Length; i++)
        {
            Vector3 p = vertices[i];
            float width = SampleScalar(widthGrid, p.X, -p.Z);
            SampleGradient(height, p.X, -p.Z, out float gradEast, out float gradNorth);
            var downhill = new Vector2(-gradEast, gradNorth);
            float slope = downhill.Length();
            float speed = Mathf.SmoothStep(0.0007f, 0.0025f, slope)
                * Mathf.Min(0.4f + 85.0f * slope, 2.2f);
            outUv[i] = new Vector2(width, speed);
            if (slope > 0)
            {
                outUv2[i] = downhill / slope * speed;
            }
        }
        // Only boundary triangles need their own vertices. For each of their
        // bank edges, interpolate the perpendicular distance in metres.
        int next = vertices.Length;
        for (int t = 0; t < triangleCount; t++)
        {
            byte flags = bankFlags[t];
            if (flags == 0)
                continue;
            int i = t * 3, start = next;
            for (int j = 0; j < 3; j++, next++)
            {
                int source = indices[i + j];
                renderVertices[next] = vertices[source];
                outUv[next] = outUv[source];
                outUv2[next] = outUv2[source];
                renderIndices[i + j] = next;
            }
            for (int e = 0; e < 3; e++)
            {
                if ((flags & (1 << e)) == 0)
                    continue;
                int b = (e + 1) % 3, c = (e + 2) % 3;
                Vector3 edge = renderVertices[start + b] - renderVertices[start + e];
                Vector3 opposite = renderVertices[start + c] - renderVertices[start + e];
                float length = new Vector2(edge.X, edge.Z).Length();
                if (length <= 0.001f)
                    continue;
                bankDistances[(start + e) * 3 + e] = 0;
                bankDistances[(start + b) * 3 + e] = 0;
                bankDistances[(start + c) * 3 + e] =
                    Mathf.Abs(edge.X * opposite.Z - edge.Z * opposite.X) / length;
            }
        }

        QuayMesh[]? quayChunks = quays.Length == 0 ? null : BuildQuays(vertices, quays);
        float[]? grid = null;
        if (Globe is { } globe)
        {
            double east = key.X * WaterwayData.TileSize, north = key.Y * WaterwayData.TileSize;
            grid = new float[renderVertices.Length * 3];
            for (int i = 0; i < renderVertices.Length; i++)
            {
                grid[i * 3] = (float)(east + renderVertices[i].X);
                grid[i * 3 + 1] = (float)(-north + renderVertices[i].Z);
            }
            var anchor = globe.UnitAt(east, north).Basis;
            globe.ProjectMesh(east, north, anchor, renderVertices, outNormals);
            if (quayChunks is not null)
            {
                for (int q = 0; q < quayChunks.Length; q++)
                    globe.ProjectMesh(east, north, anchor, quayChunks[q].Vertices, quayChunks[q].Normals);
            }
        }

        WaterChunk[] waterChunks = SplitWaterChunks(
            renderVertices, outNormals, outUv, outUv2, renderIndices, bankDistances, grid, scratch);
        return new TileMesh
        {
            WaterChunks = waterChunks,
            Quays = quayChunks,
        };

        void AddEdge(int a, int b)
        {
            long packed = EdgeKey(a, b);
            edgeUse[packed] = edgeUse.TryGetValue(packed, out int uses) ? uses + 1 : 1;
        }
    }

    private static WaterChunk[] SplitWaterChunks(
        Vector3[] vertices, Vector3[] normals, Vector2[] uv, Vector2[] uv2,
        int[] indices, float[] bankDistances, float[]? grid, WorkerScratch scratch)
    {
        int totalTriangles = indices.Length / 3;
        if (totalTriangles <= WaterChunkMaxTriangles)
        {
            return new[]
            {
                new WaterChunk
                {
                    Vertices = vertices,
                    Normals = normals,
                    Uv = uv,
                    Uv2 = uv2,
                    Indices = indices,
                    BankDistances = bankDistances,
                    Grid = grid,
                },
            };
        }

        int chunkCount = (totalTriangles + WaterChunkMaxTriangles - 1) / WaterChunkMaxTriangles;
        var chunks = new WaterChunk[chunkCount];
        if (scratch.RemapSlot.Length < vertices.Length)
        {
            int newCap = Math.Max(vertices.Length, scratch.RemapSlot.Length * 2);
            scratch.RemapSlot = new int[newCap];
            scratch.RemapStamp = new int[newCap];
        }
        int[] remapSlot = scratch.RemapSlot;
        int[] remapStamp = scratch.RemapStamp;

        for (int c = 0; c < chunkCount; c++)
        {
            int triStart = c * WaterChunkMaxTriangles;
            int triCount = Math.Min(WaterChunkMaxTriangles, totalTriangles - triStart);
            int idxStart = triStart * 3;
            int idxCount = triCount * 3;

            int epoch = ++scratch.RemapEpoch;
            if (epoch == 0)
            {
                Array.Clear(remapStamp);
                epoch = ++scratch.RemapEpoch;
            }

            var localIndices = new int[idxCount];
            int uniqueVerts = 0;
            for (int k = 0; k < idxCount; k++)
            {
                int srcV = indices[idxStart + k];
                if (remapStamp[srcV] != epoch)
                {
                    remapStamp[srcV] = epoch;
                    remapSlot[srcV] = uniqueVerts++;
                }
                localIndices[k] = remapSlot[srcV];
            }

            var cVerts = new Vector3[uniqueVerts];
            var cNorms = new Vector3[uniqueVerts];
            var cUv = new Vector2[uniqueVerts];
            var cUv2 = new Vector2[uniqueVerts];
            var cBank = new float[uniqueVerts * 3];
            float[]? cGrid = grid is not null ? new float[uniqueVerts * 3] : null;

            int copyEpoch = ++scratch.RemapEpoch;
            if (copyEpoch == 0)
            {
                Array.Clear(remapStamp);
                copyEpoch = ++scratch.RemapEpoch;
            }

            for (int k = 0; k < idxCount; k++)
            {
                int srcV = indices[idxStart + k];
                if (remapStamp[srcV] == copyEpoch)
                    continue;
                remapStamp[srcV] = copyEpoch;
                int dstV = localIndices[k];
                cVerts[dstV] = vertices[srcV];
                cNorms[dstV] = normals[srcV];
                cUv[dstV] = uv[srcV];
                cUv2[dstV] = uv2[srcV];
                int sb = srcV * 3, db = dstV * 3;
                cBank[db] = bankDistances[sb];
                cBank[db + 1] = bankDistances[sb + 1];
                cBank[db + 2] = bankDistances[sb + 2];
                if (cGrid is not null && grid is not null)
                {
                    cGrid[db] = grid[sb];
                    cGrid[db + 1] = grid[sb + 1];
                    cGrid[db + 2] = grid[sb + 2];
                }
            }

            chunks[c] = new WaterChunk
            {
                Vertices = cVerts,
                Normals = cNorms,
                Uv = cUv,
                Uv2 = cUv2,
                Indices = localIndices,
                BankDistances = cBank,
                Grid = cGrid,
            };
        }

        return chunks;
    }

    private static long EdgeKey(int a, int b) =>
        ((long)Math.Min(a, b) << 32) | (uint)Math.Max(a, b);

    private static QuayMesh[]? BuildQuays(Vector3[] surface, int[] edges)
    {
        // Pass 1: count valid non-degenerate quay edges so we allocate exact-sized chunk
        // arrays once (eliminates the double LOH allocation of List.ToArray()).
        int validEdges = 0;
        for (int i = 0; i < edges.Length; i += 2)
        {
            Vector3 along = surface[edges[i + 1]] - surface[edges[i]];
            if (along.X * along.X + along.Z * along.Z > 1e-12f)
                validEdges++;
        }
        if (validEdges == 0)
            return null;

        int chunkCount = (validEdges + QuayChunkMaxEdges - 1) / QuayChunkMaxEdges;
        var chunks = new QuayMesh[chunkCount];
        int edgeOffset = 0;
        int srcIndex = 0;
        for (int c = 0; c < chunkCount; c++)
        {
            int chunkEdges = Math.Min(QuayChunkMaxEdges, validEdges - edgeOffset);
            int vertCount = chunkEdges * 30;
            var vertices = new Vector3[vertCount];
            var normals = new Vector3[vertCount];
            var colours = new Color[vertCount];
            int cursor = 0;
            int emitted = 0;

            while (emitted < chunkEdges && srcIndex < edges.Length)
            {
                Vector3 a = surface[edges[srcIndex]], b = surface[edges[srcIndex + 1]];
                srcIndex += 2;
                Vector3 along = b - a;
                if (along.X * along.X + along.Z * along.Z <= 1e-12f)
                    continue;
                Vector3 landward = new Vector3(-along.Z, 0, along.X).Normalized();
                EmitQuayRow(vertices, normals, colours, ref cursor, a, b, landward, -0.45f, 0.45f, 0, 0, -landward, new Color(0.26f, 0.24f, 0.20f));
                EmitQuayRow(vertices, normals, colours, ref cursor, a, b, landward, 0.45f, 2.25f, 0, 0, -landward, new Color(0.48f, 0.44f, 0.38f));
                EmitQuayRow(vertices, normals, colours, ref cursor, a, b, landward, 2.25f, 2.55f, 0, 0, -landward, new Color(0.61f, 0.58f, 0.51f));
                EmitQuayRow(vertices, normals, colours, ref cursor, a, b, landward, 2.55f, 2.55f, 0, 1.20f, Vector3.Up, new Color(0.66f, 0.63f, 0.56f));
                EmitQuayRow(vertices, normals, colours, ref cursor, a, b, landward, 2.55f, -0.45f, 1.20f, 1.20f, landward, new Color(0.42f, 0.38f, 0.33f));
                emitted++;
            }

            chunks[c] = new QuayMesh(vertices, normals, colours);
            edgeOffset += chunkEdges;
        }
        return chunks;
    }

    private static void EmitQuayRow(
        Vector3[] vertices, Vector3[] normals, Color[] colours, ref int cursor,
        Vector3 a, Vector3 b, Vector3 landward,
        float h0, float h1, float w0, float w1, Vector3 normal, Color colour)
    {
        Vector3 p = Vector3.Up * h0 + landward * w0;
        Vector3 q = Vector3.Up * h1 + landward * w1;
        vertices[cursor] = a + p;
        vertices[cursor + 1] = b + p;
        vertices[cursor + 2] = b + q;
        vertices[cursor + 3] = a + p;
        vertices[cursor + 4] = b + q;
        vertices[cursor + 5] = a + q;
        for (int j = 0; j < 6; j++)
        {
            normals[cursor + j] = normal;
            colours[cursor + j] = colour;
        }
        cursor += 6;
    }

    /// <summary>
    /// Creates all water and quay chunks synchronously (used during loading prewarm).
    /// </summary>
    private void CreateNode(Vector2I key, TileMesh data)
    {
        Node3D container = CreateWaterContainer(key);
        for (int i = 0; i < data.WaterChunks.Length; i++)
            CreateWaterChunkChild(container, data.WaterChunks[i], i);
        if (data.Quays is { } quays)
        {
            for (int i = 0; i < quays.Length; i++)
                CreateQuayChild(container, quays[i], i);
        }
    }

    private Node3D CreateWaterContainer(Vector2I key)
    {
        var container = new Node3D
        {
            Name = $"Water_{key.X}_{key.Y}",
            Position = new Vector3(key.X * WaterwayData.TileSize, 0, -key.Y * WaterwayData.TileSize),
        };
        AddChild(container);
        Globe?.Place(container, key.X * WaterwayData.TileSize, key.Y * WaterwayData.TileSize, exactMesh: true);
        _meshes.Add(key, container);
        return container;
    }

    private void CreateWaterChunkChild(Node3D container, WaterChunk data, int chunkIndex)
    {
        using var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Vertex, data.Vertices);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Normal, data.Normals);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV, data.Uv);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.TexUV2, data.Uv2);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Custom0, data.BankDistances);
        MeshRelease.SetArray(arrays, Mesh.ArrayType.Index, data.Indices);
        using var mesh = new ArrayMesh(); // the node keeps it; it goes with the node
        var bankFormat = (Mesh.ArrayFormat)((ulong)Mesh.ArrayCustomFormat.RgbFloat
            << (int)Mesh.ArrayFormat.FormatCustom0Shift);
        if (data.Grid is { } grid)
        {
            MeshRelease.SetArray(arrays, Mesh.ArrayType.Custom1, grid);
            bankFormat |= (Mesh.ArrayFormat)((ulong)Mesh.ArrayCustomFormat.RgbFloat
                << (int)Mesh.ArrayFormat.FormatCustom1Shift);
        }
        MeshRelease.AddSurface(mesh, arrays, bankFormat);
        var node = new MeshInstance3D
        {
            Name = chunkIndex == 0 ? "WaterSurface" : $"WaterSurface_{chunkIndex}",
            Mesh = mesh,
            MaterialOverride = _material,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        node.SetInstanceShaderParameter("mapped_surface", true);
        if (_fadeToMask)
            node.SetInstanceShaderParameter("fade_to_bank_mask", true);
        container.AddChild(node);
    }

    private void CreateQuayChild(Node3D parent, QuayMesh quay, int chunkIndex)
    {
        _quayMaterial ??= new StandardMaterial3D
        {
            VertexColorUseAsAlbedo = true,
            VertexColorIsSrgb = true,
            CullMode = BaseMaterial3D.CullModeEnum.Disabled,
            Roughness = 0.89f,
        };
        using var wallArrays = new Godot.Collections.Array();
        wallArrays.Resize((int)Mesh.ArrayType.Max);
        MeshRelease.SetArray(wallArrays, Mesh.ArrayType.Vertex, quay.Vertices);
        MeshRelease.SetArray(wallArrays, Mesh.ArrayType.Normal, quay.Normals);
        MeshRelease.SetArray(wallArrays, Mesh.ArrayType.Color, quay.Colours);
        using var walls = new ArrayMesh();
        MeshRelease.AddSurface(walls, wallArrays);
        parent.AddChild(new MeshInstance3D
        {
            Name = chunkIndex == 0 ? "QuayWalls" : $"QuayWalls_{chunkIndex}",
            Mesh = walls,
            MaterialOverride = _quayMaterial,
            VisibilityRangeEnd = 9000.0f,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        });
    }

    private static void FillHeightGaps(float[] height, bool[] filled, float[] next, bool[] nextFilled)
    {
        Array.Copy(height, next, height.Length);
        Array.Copy(filled, nextFilled, filled.Length);
        for (int pass = 0; pass < 24; pass++)
        {
            bool changed = false;
            for (int y = 0; y < HeightCells; y++)
            for (int x = 0; x < HeightCells; x++)
            {
                int cell = y * HeightCells + x;
                if (nextFilled[cell])
                    continue;
                float sum = 0.0f;
                int count = 0;
                for (int dy = -1; dy <= 1; dy++)
                for (int dx = -1; dx <= 1; dx++)
                {
                    int nx = x + dx, ny = y + dy;
                    if (nx < 0 || ny < 0 || nx >= HeightCells || ny >= HeightCells)
                        continue;
                    int neighbour = ny * HeightCells + nx;
                    if (!nextFilled[neighbour])
                        continue;
                    sum += next[neighbour];
                    count++;
                }
                if (count > 0)
                {
                    height[cell] = sum / count;
                    filled[cell] = true;
                    changed = true;
                }
            }
            Array.Copy(height, next, height.Length);
            Array.Copy(filled, nextFilled, filled.Length);
            if (!changed)
                break;
        }
    }

    private static void SampleGradient(
        float[] height, float east, float north, out float gradEast, out float gradNorth)
    {
        float x = east / HeightCell - 0.5f;
        float y = north / HeightCell - 0.5f;
        int x0 = Math.Clamp((int)Mathf.Floor(x), 0, HeightCells - 2);
        int y0 = Math.Clamp((int)Mathf.Floor(y), 0, HeightCells - 2);
        float fx = Mathf.Clamp(x - x0, 0.0f, 1.0f);
        float fy = Mathf.Clamp(y - y0, 0.0f, 1.0f);
        float h00 = height[y0 * HeightCells + x0];
        float h10 = height[y0 * HeightCells + x0 + 1];
        float h01 = height[(y0 + 1) * HeightCells + x0];
        float h11 = height[(y0 + 1) * HeightCells + x0 + 1];
        gradEast = ((h10 - h00) * (1.0f - fy) + (h11 - h01) * fy) / HeightCell;
        gradNorth = ((h01 - h00) * (1.0f - fx) + (h11 - h10) * fx) / HeightCell;
    }

    private static float SampleScalar(float[] grid, float east, float north)
    {
        float x = east / HeightCell - 0.5f;
        float y = north / HeightCell - 0.5f;
        int x0 = Math.Clamp((int)Mathf.Floor(x), 0, HeightCells - 2);
        int y0 = Math.Clamp((int)Mathf.Floor(y), 0, HeightCells - 2);
        float fx = Mathf.Clamp(x - x0, 0.0f, 1.0f);
        float fy = Mathf.Clamp(y - y0, 0.0f, 1.0f);
        float a = Mathf.Lerp(grid[y0 * HeightCells + x0], grid[y0 * HeightCells + x0 + 1], fx);
        float b = Mathf.Lerp(grid[(y0 + 1) * HeightCells + x0],
            grid[(y0 + 1) * HeightCells + x0 + 1], fx);
        return Mathf.Lerp(a, b, fy);
    }

    /// <summary>Separable box blur, used to smooth the width field across triangles.</summary>
    private static void BoxBlur(float[] grid, float[] temp, int radius, int passes)
    {
        for (int pass = 0; pass < passes; pass++)
        {
            for (int y = 0; y < HeightCells; y++)
            for (int x = 0; x < HeightCells; x++)
            {
                float sum = 0.0f;
                int count = 0;
                for (int dx = -radius; dx <= radius; dx++)
                {
                    int nx = x + dx;
                    if (nx < 0 || nx >= HeightCells)
                        continue;
                    sum += grid[y * HeightCells + nx];
                    count++;
                }
                temp[y * HeightCells + x] = sum / count;
            }
            for (int y = 0; y < HeightCells; y++)
            for (int x = 0; x < HeightCells; x++)
            {
                float sum = 0.0f;
                int count = 0;
                for (int dy = -radius; dy <= radius; dy++)
                {
                    int ny = y + dy;
                    if (ny < 0 || ny >= HeightCells)
                        continue;
                    sum += temp[ny * HeightCells + x];
                    count++;
                }
                grid[y * HeightCells + x] = sum / count;
            }
        }
    }

    private static void NearestBank(
        float east, float north, Vector3[] vertices, List<int> bankA, List<int> bankB,
        int[] binOffsets, int[] binEntries, out float distance)
    {
        distance = 1e9f;
        if (bankA.Count == 0)
            return;
        int gx = Math.Clamp((int)(east / BankBin), 0, BankBins - 1);
        int gy = Math.Clamp((int)(north / BankBin), 0, BankBins - 1);
        for (int ring = 0; ring <= 12; ring++)
        {
            for (int y = Math.Max(0, gy - ring); y <= Math.Min(BankBins - 1, gy + ring); y++)
            for (int x = Math.Max(0, gx - ring); x <= Math.Min(BankBins - 1, gx + ring); x++)
            {
                if (ring > 0 && x != gx - ring && x != gx + ring
                    && y != gy - ring && y != gy + ring)
                    continue;
                int bIdx = y * BankBins + x;
                int start = binOffsets[bIdx];
                int end = binOffsets[bIdx + 1];
                for (int eIdx = start; eIdx < end; eIdx++)
                {
                    int edge = binEntries[eIdx];
                    Vector3 a = vertices[bankA[edge]], b = vertices[bankB[edge]];
                    float ae = a.X, an = -a.Z;
                    float be = b.X, bn = -b.Z;
                    float de = be - ae, dn = bn - an;
                    float lengthSquared = de * de + dn * dn;
                    float t = lengthSquared <= 1e-8f ? 0.0f
                        : Mathf.Clamp(((east - ae) * de + (north - an) * dn) / lengthSquared, 0.0f, 1.0f);
                    float dx = east - (ae + t * de);
                    float dy = north - (an + t * dn);
                    float candidate = dx * dx + dy * dy;
                    if (candidate < distance)
                    {
                        distance = candidate;
                    }
                }
            }
            if (distance < 1e8f && ring * BankBin > Mathf.Sqrt(distance) + BankBin)
                break;
        }
        distance = distance < 1e8f ? Mathf.Sqrt(distance) : 2000.0f;
    }

    private static bool OnTileBorder(Vector3 a, Vector3 b)
    {
        const float epsilon = 0.5f;
        float ae = a.X, an = -a.Z, be = b.X, bn = -b.Z;
        bool east = Mathf.Abs(ae) < epsilon && Mathf.Abs(be) < epsilon;
        bool west = Mathf.Abs(ae - WaterwayData.TileSize) < epsilon
            && Mathf.Abs(be - WaterwayData.TileSize) < epsilon;
        bool south = Mathf.Abs(an) < epsilon && Mathf.Abs(bn) < epsilon;
        bool north = Mathf.Abs(an - WaterwayData.TileSize) < epsilon
            && Mathf.Abs(bn - WaterwayData.TileSize) < epsilon;
        return east || west || south || north;
    }

}
