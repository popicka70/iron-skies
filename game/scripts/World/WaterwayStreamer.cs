using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;

namespace IronSkies.Game.World;

/// <summary>Render the water-tile neighbourhood in the same frame as the terrain.</summary>
internal sealed partial class WaterwayStreamer : Node3D
{
    private int _radius;
    private bool _fadeToMask;
    private const int BankBin = 128;
    private const int BankBins = WaterwayData.TileSize / BankBin;
    private const int HeightCell = 100;
    private const int HeightCells = WaterwayData.TileSize / HeightCell;
    private readonly Dictionary<Vector2I, MeshInstance3D> _meshes = new();
    private readonly HashSet<Vector2I> _failed = new();
    private readonly List<Vector2I> _remove = new();
    private WaterwayData _data = null!;
    private ShaderMaterial _material = null!;
    private Vector2I _focus;
    private bool _hasFocus;
    private Task<WaterwayData.Tile?>? _read;
    private Vector2I _reading;
    // Stream-stall: the heavy per-tile shading-array computation runs on a worker
    // thread (it was 20-72 ms of synchronous main-thread work per tile, the dominant
    // startup stall). Only the cheap ArrayMesh/node creation stays on the main thread.
    private Task<TileMesh>? _build;
    private Vector2I _building;

    /// <summary>The computed render arrays for one water tile (main-thread-independent).</summary>
    private sealed class TileMesh
    {
        public required Vector3[] Vertices { get; init; }
        public required Vector3[] Normals { get; init; }
        public required Vector2[] Uv { get; init; }
        public required Vector2[] Uv2 { get; init; }
        public required int[] Indices { get; init; }
    }

    internal void Build(WaterwayData data, ShaderMaterial material, bool fadeToMask)
    {
        _data = data;
        _material = material;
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
            if (!InRange(key))
                _remove.Add(key);
        foreach (Vector2I key in _remove)
        {
            _meshes[key].QueueFree();
            _meshes.Remove(key);
        }
        SetProcess(true);
    }

    private bool InRange(Vector2I key) =>
        System.Math.Abs(key.X - _focus.X) <= _radius && System.Math.Abs(key.Y - _focus.Y) <= _radius;

    public override void _Process(double delta)
    {
        // Stream-stall: apply a finished worker build (cheap ArrayMesh/node creation
        // only; the 20-72 ms shading-array computation already ran off-thread).
        if (_build is not null)
        {
            if (!_build.IsCompleted)
                return;

            long createStart = System.Diagnostics.Stopwatch.GetTimestamp();
            TileMesh mesh = _build.GetAwaiter().GetResult();
            _build = null;
            if (InRange(_building))
                CreateNode(_building, mesh);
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
                WaterwayData.Tile t = tile;
                _build = Task.Run(() => ComputeTileMesh(t));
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
        SetProcess(false);
    }

    /// <summary>
    /// Builds the render mesh and adds the shading attributes the geometry does
    /// not carry: distance to the nearest bank (width), the flow direction and
    /// a flow speed from the surface's downhill gradient. The pack format is
    /// untouched; everything here is derived from the accepted triangles.
    /// </summary>
    private static TileMesh ComputeTileMesh(WaterwayData.Tile tile)
    {
        Vector3[] vertices = tile.Vertices;
        int[] indices = tile.Indices;
        int triangleCount = indices.Length / 3;

        var edgeUse = new Dictionary<long, int>(indices.Length);
        for (int i = 0; i < indices.Length; i += 3)
        {
            AddEdge(indices[i], indices[i + 1]);
            AddEdge(indices[i + 1], indices[i + 2]);
            AddEdge(indices[i + 2], indices[i]);
        }

        var bankA = new List<int>();
        var bankB = new List<int>();
        var bankBins = new List<int>?[BankBins * BankBins];
        foreach ((long packed, int uses) in edgeUse)
        {
            if (uses != 1)
                continue;
            int a = (int)(packed >> 32);
            int b = (int)(packed & 0xFFFFFFFF);
            if (OnTileBorder(vertices[a], vertices[b]))
                continue;
            int edge = bankA.Count;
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
                (bankBins[y * BankBins + x] ??= new List<int>()).Add(edge);
        }

        // Height field on a 100 m grid: the surface heights encode the downhill
        // profile, so the gradient gives the flow direction and a rough speed.
        var height = new float[HeightCells * HeightCells];
        var counts = new int[height.Length];
        var filled = new bool[height.Length];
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
        FillHeightGaps(height, filled);

        // Per-triangle shading attributes. Width is averaged over a few hundred
        // metres afterwards: a raw per-triangle distance to the bank steps at every
        // large triangle and reads as facets on a broad river.
        var triEast = new float[triangleCount];
        var triNorth = new float[triangleCount];
        var triWidth = new float[triangleCount];
        var triSpeed = new float[triangleCount];
        var triFlow = new Vector2[triangleCount];
        for (int t = 0; t < triangleCount; t++)
        {
            int ia = indices[t * 3], ib = indices[t * 3 + 1], ic = indices[t * 3 + 2];
            Vector3 a = vertices[ia], b = vertices[ib], c = vertices[ic];
            float east = (a.X + b.X + c.X) / 3.0f;
            float north = -(a.Z + b.Z + c.Z) / 3.0f;
            triEast[t] = east;
            triNorth[t] = north;

            NearestBank(east, north, vertices, bankA, bankB, bankBins,
                out float bankDistance);
            triWidth[t] = Mathf.Clamp(bankDistance * 2.0f, 1.0f, 4000.0f);

            SampleGradient(height, east, north, out float gradEast, out float gradNorth);
            float slope = Mathf.Sqrt(gradEast * gradEast + gradNorth * gradNorth);
            if (slope > 0.0012f)
            {
                triFlow[t] = new Vector2(-gradEast, gradNorth).Normalized();
                triSpeed[t] = Mathf.Clamp(0.4f + 85.0f * slope, 0.35f, 2.2f);
            }
        }

        var widthGrid = new float[HeightCells * HeightCells];
        var widthCounts = new int[widthGrid.Length];
        var widthFilled = new bool[widthGrid.Length];
        for (int t = 0; t < triangleCount; t++)
        {
            int x = Math.Clamp((int)(triEast[t] / HeightCell), 0, HeightCells - 1);
            int y = Math.Clamp((int)(triNorth[t] / HeightCell), 0, HeightCells - 1);
            int cell = y * HeightCells + x;
            widthGrid[cell] += triWidth[t];
            widthCounts[cell]++;
            widthFilled[cell] = true;
        }
        for (int i = 0; i < widthGrid.Length; i++)
            if (widthFilled[i])
                widthGrid[i] /= widthCounts[i];
        FillHeightGaps(widthGrid, widthFilled);
        BoxBlur(widthGrid, radius: 2, passes: 3);

        var outVertices = new Vector3[triangleCount * 3];
        var outNormals = new Vector3[triangleCount * 3];
        var outUv = new Vector2[triangleCount * 3];
        var outUv2 = new Vector2[triangleCount * 3];
        var outIndices = new int[triangleCount * 3];

        Vector3 up = Vector3.Up;
        for (int t = 0; t < triangleCount; t++)
        {
            int ia = indices[t * 3], ib = indices[t * 3 + 1], ic = indices[t * 3 + 2];
            float width = SampleScalar(widthGrid, triEast[t], triNorth[t]);
            for (int corner = 0; corner < 3; corner++)
            {
                int source = corner == 0 ? ia : corner == 1 ? ib : ic;
                int target = t * 3 + corner;
                outVertices[target] = vertices[source];
                outNormals[target] = up;
                outUv[target] = new Vector2(width, triSpeed[t]);
                outUv2[target] = triFlow[t];
                outIndices[target] = target;
            }
        }

        return new TileMesh
        {
            Vertices = outVertices,
            Normals = outNormals,
            Uv = outUv,
            Uv2 = outUv2,
            Indices = outIndices,
        };

        void AddEdge(int a, int b)
        {
            long packed = a < b
                ? ((long)a << 32) | (uint)b
                : ((long)b << 32) | (uint)a;
            edgeUse[packed] = edgeUse.TryGetValue(packed, out int uses) ? uses + 1 : 1;
        }
    }

    /// <summary>
    /// Creates the ArrayMesh and node from the worker-computed arrays. Cheap; the
    /// 20-72 ms shading-array computation already ran on a worker thread.
    /// </summary>
    private void CreateNode(Vector2I key, TileMesh data)
    {
        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = data.Vertices;
        arrays[(int)Mesh.ArrayType.Normal] = data.Normals;
        arrays[(int)Mesh.ArrayType.TexUV] = data.Uv;
        arrays[(int)Mesh.ArrayType.TexUV2] = data.Uv2;
        arrays[(int)Mesh.ArrayType.Index] = data.Indices;
        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        var node = new MeshInstance3D
        {
            Name = $"Water_{key.X}_{key.Y}",
            Mesh = mesh,
            Position = new Vector3(key.X * WaterwayData.TileSize, 0, -key.Y * WaterwayData.TileSize),
            MaterialOverride = _material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
        };
        if (_fadeToMask)
            node.SetInstanceShaderParameter("fade_to_bank_mask", true);
        AddChild(node);
        _meshes.Add(key, node);
    }

    private static void FillHeightGaps(float[] height, bool[] filled)
    {
        var next = new float[height.Length];
        var nextFilled = new bool[height.Length];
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
    private static void BoxBlur(float[] grid, int radius, int passes)
    {
        var temp = new float[grid.Length];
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
        List<int>?[] bins, out float distance)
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
                List<int>? list = bins[y * BankBins + x];
                if (list is null)
                    continue;
                foreach (int edge in list)
                {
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
