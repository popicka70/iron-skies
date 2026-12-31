using System;
using System.Buffers;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using BitOperations = System.Numerics.BitOperations;

namespace IronSkies.Game.World;

/// <summary>Render-only bank coverage painted on the same curved mesh as the far orthophoto.</summary>
internal sealed partial class FarWaterMask : Node
{
    private const int PageTiles = 4;
    private const int PageMetres = PageTiles * WaterwayData.TileSize;
    private const int Side = 14; // At least 208 km in every direction from the focus.
    private const int Pixels = 512;
    private const int Apron = 4;
    private const int Size = Pixels + 2 * Apron;
    private const int Samples = 4;
    private const double SampleScale = Pixels * Samples / (double)PageMetres;
    private readonly Vector2I?[] _resident = new Vector2I?[Side * Side];
    private readonly byte[] _visible = new byte[Side * Side];
    private readonly CancellationTokenSource _stop = new();
    private WaterwayData _data = null!;
    private ShaderMaterial _material = null!;
    private ShaderMaterial? _lowlandMaterial;
    private Texture2DArray? _pages;
    private ImageTexture? _lookup;
    private RenderOrigin? _origin;
    private Vector2I _focus;
    private bool _hasFocus;
    private Task<Image?>? _worker;
    private Vector2I _pending;
    private double _range = TerrainWorld.DefaultViewRangeMeters;
    private bool _lookupDirty;

    internal bool IsPending => _worker is not null;

    internal void Build(WaterwayData data, ShaderMaterial material, ShaderMaterial? lowlandMaterial = null)
    {
        _data = data;
        _material = material;
        _lowlandMaterial = lowlandMaterial;
        SetProcess(false);
    }

    private void SetShaderParam(StringName name, Variant value)
    {
        _material.SetShaderParameter(name, value);
        _lowlandMaterial?.SetShaderParameter(name, value);
    }

    internal void SetRenderOrigin(RenderOrigin origin)
    {
        _origin = origin;
        SetShaderParam("river_mask_origin",
            new Vector2((float)origin.East, (float)-origin.North));
    }

    internal void SetFocus(double east, double north, double range)
    {
        // Page-aligned residency, but reprioritize when crossing an 8 km tile.
        Vector2I focus = WaterwayData.Key(east, north);
        range = Math.Ceiling(range / WaterwayData.TileSize) * WaterwayData.TileSize;
        if (_hasFocus && focus == _focus && range == _range)
            return;
        _hasFocus = true;
        _focus = focus;
        _range = range;
        _lookupDirty = true;
        SetProcess(true);
    }

    public override void _ExitTree()
    {
        _stop.Cancel();
        _worker?.GetAwaiter().GetResult()?.Dispose();
        _stop.Dispose();
    }

    public override void _Process(double delta)
    {
        using PerfTrace.MainSpan span = PerfTrace.Span("far-water-mask");
        if (StreamBudget.RemainingMilliseconds <= 0)
            return;
        long start = Stopwatch.GetTimestamp();
        if (_lookupDirty && _lookup is not null)
            UpdateLookup();
        if (_worker is not null)
        {
            if (!_worker.IsCompleted)
            {
                RecordBudget(start);
                return;
            }
            Image? image = _worker.GetAwaiter().GetResult();
            _worker = null;
            using var raster = image;
            if (InWindow(_pending))
            {
                int slot = Slot(_pending);
                if (image is not null)
                {
                    if (_pages is null && !CreateTextures())
                    {
                        SetProcess(false);
                        RecordBudget(start);
                        return;
                    }
                    _pages!.UpdateLayer(image, slot);
                }
                _resident[slot] = _pending;
                _visible[slot] = image is null ? (byte)0 : (byte)255;
                if (_lookup is not null)
                    UpdateLookup();
            }
        }

        Vector2I first = FirstPage();
        double best = double.PositiveInfinity;
        Vector2I nearest = default;
        for (int y = first.Y; y < first.Y + Side; y++)
        for (int x = first.X; x < first.X + Side; x++)
        {
            var page = new Vector2I(x, y);
            if (_resident[Slot(page)] == page)
                continue;
            double dx = Math.Max(0, Math.Abs(x * PageTiles + PageTiles * 0.5 - (_focus.X + 0.5))
                - PageTiles * 0.5) * WaterwayData.TileSize;
            double dy = Math.Max(0, Math.Abs(y * PageTiles + PageTiles * 0.5 - (_focus.Y + 0.5))
                - PageTiles * 0.5) * WaterwayData.TileSize;
            double distance = dx * dx + dy * dy;
            if (distance < best && distance <= _range * _range)
            {
                best = distance;
                nearest = page;
            }
        }
        if (double.IsFinite(best))
        {
            _pending = nearest;
            CancellationToken stop = _stop.Token;
            _worker = Task.Run(() => RasterizePage(_data, nearest, stop));
        }
        else
        {
            SetProcess(false);
        }
        RecordBudget(start);
    }

    private static void RecordBudget(long start)
    {
        double elapsed = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
        StreamBudget.Consume(elapsed);
        PerfTrace.AddWater(elapsed);
    }

    private Vector2I FirstPage() => new(
        (int)Math.Floor((_focus.X + 0.5) / PageTiles + 0.5) - Side / 2,
        (int)Math.Floor((_focus.Y + 0.5) / PageTiles + 0.5) - Side / 2);

    private bool InWindow(Vector2I page)
    {
        Vector2I offset = page - FirstPage();
        return offset.X >= 0 && offset.X < Side && offset.Y >= 0 && offset.Y < Side;
    }

    private static int Slot(Vector2I page) =>
        Mathf.PosMod(page.Y, Side) * Side + Mathf.PosMod(page.X, Side);

    internal void Prewarm()
    {
        if (_pages is null && DisplayServer.GetName() != "headless")
            CreateTextures();
    }

    private bool CreateTextures()
    {
        var empty = Image.CreateEmpty(Size, Size, true, Image.Format.R8);
        var layers = new Godot.Collections.Array<Image>();
        for (int i = 0; i < _resident.Length; i++)
            layers.Add(empty);
        var pages = new Texture2DArray();
        Error error = pages.CreateFromImages(layers);
        if (error != Error.Ok)
        {
            GD.PushError($"Water: cannot allocate far coverage pages: {error}");
            return false;
        }
        _pages = pages;
        _lookup = ImageTexture.CreateFromImage(Image.CreateEmpty(Side, Side, false, Image.Format.R8));
        SetShaderParam("river_mask_pages", _pages);
        SetShaderParam("river_mask_lookup", _lookup);
        if (_origin is { } origin)
            SetRenderOrigin(origin);
        SetShaderParam("river_mask_enabled", true);
        return true;
    }

    private void UpdateLookup()
    {
        Vector2I first = FirstPage();
        Span<byte> visible = stackalloc byte[Side * Side];
        visible.Clear();
        for (int i = 0; i < _resident.Length; i++)
            if (_resident[i] is { } p && InWindow(p))
                visible[i] = _visible[i];
        using var image = Image.CreateFromData(Side, Side, false, Image.Format.R8, visible.ToArray());
        _lookup!.Update(image);
        SetShaderParam("river_mask_first_page", (Vector2)first);
        _lookupDirty = false;
    }

    private static Image? RasterizePage(WaterwayData data, Vector2I page, CancellationToken stop)
    {
        ushort[]? coverage = null;
        Vector2I first = page * PageTiles;
        try
        {
            // Raster into the apron as well, so filtering across a page boundary
            // sees the neighbouring bank instead of a clamped copy of the last pixel.
            for (int n = -1; n <= PageTiles; n++)
            for (int e = -1; e <= PageTiles; e++)
            {
                if (stop.IsCancellationRequested)
                    return null;
                if (data.ReadGeometry(first + new Vector2I(e, n)) is not { } tile)
                    continue;
                if (coverage is null)
                {
                    coverage = ArrayPool<ushort>.Shared.Rent(Size * Size);
                    Array.Clear(coverage, 0, Size * Size);
                }
                for (int i = 0; i < tile.Indices.Length; i += 3)
                {
                    Vector3 a = tile.Vertices[tile.Indices[i]];
                    Vector3 b = tile.Vertices[tile.Indices[i + 1]];
                    Vector3 c = tile.Vertices[tile.Indices[i + 2]];
                    RasterizeTriangle(coverage, a, b, c, e * WaterwayData.TileSize, n * WaterwayData.TileSize);
                }
            }
            if (coverage is null)
                return null;
            byte[] bytes = ArrayPool<byte>.Shared.Rent(Size * Size);
            try
            {
                for (int i = 0; i < Size * Size; i++)
                    bytes[i] = (byte)((BitOperations.PopCount(coverage[i]) * 255 + 8) / 16);
                byte[] mipChain = IronSkies.FlightModel.World.FarWaterMaskMip.BuildMipChain(
                    bytes.AsSpan(0, Size * Size), Size);
                return Image.CreateFromData(Size, Size, true, Image.Format.R8, mipChain);
            }
            finally
            {
                ArrayPool<byte>.Shared.Return(bytes);
            }
        }
        finally
        {
            if (coverage is not null)
                ArrayPool<ushort>.Shared.Return(coverage);
        }
    }

    private static void RasterizeTriangle(
        ushort[] coverage, Vector3 a, Vector3 b, Vector3 c, int east, int north)
    {
        var av = ToSample(a);
        var bv = ToSample(b);
        var cv = ToSample(c);
        int first = Math.Max(0, (int)Math.Ceiling(Math.Min(av.Y, Math.Min(bv.Y, cv.Y))));
        int last = Math.Min(Size * Samples, (int)Math.Ceiling(Math.Max(av.Y, Math.Max(bv.Y, cv.Y))));
        for (int y = first; y < last; y++)
        {
            double left = double.PositiveInfinity, right = double.NegativeInfinity;
            Edge(av, bv, y, ref left, ref right);
            Edge(bv, cv, y, ref left, ref right);
            Edge(cv, av, y, ref left, ref right);
            if (!(left < right))
                continue;
            int x0 = Math.Max(0, (int)Math.Ceiling(left));
            int x1 = Math.Min(Size * Samples, (int)Math.Ceiling(right));
            int row = y / Samples * Size;
            int shift = (y % Samples) * Samples;
            for (int x = x0; x < x1; x++)
                coverage[row + x / Samples] |= (ushort)(1 << (shift + x % Samples));
        }

        (double X, double Y) ToSample(Vector3 p) =>
            ((p.X + east) * SampleScale + Apron * Samples - 0.5,
             (north - p.Z) * SampleScale + Apron * Samples - 0.5);

        static void Edge((double X, double Y) a, (double X, double Y) b, int y,
            ref double left, ref double right)
        {
            if (y < Math.Min(a.Y, b.Y) || y >= Math.Max(a.Y, b.Y))
                return;
            double x = a.X + (b.X - a.X) * ((y - a.Y) / (b.Y - a.Y));
            left = Math.Min(left, x);
            right = Math.Max(right, x);
        }
    }
}
