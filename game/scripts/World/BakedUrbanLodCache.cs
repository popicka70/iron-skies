using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Text.Json;
using System.Threading;
using Godot;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.World;

/// <summary>
/// Sliding 5×5 grid of mipmapped 1024×1024 baked distant-LOD urban tiles (Spec 0050 / ADR-0026).
/// Covers 40 km × 40 km around focus at 8,000 m blocks (~7.8 m/px DXT1, ~17 MiB VRAM total).
/// Worker-decodes JPEG tiles asynchronously and commits at most one layer per frame with
/// zero steady-state managed heap allocations; rural/sea blocks stay empty (lookup texel = 0).
/// </summary>
internal sealed class BakedUrbanLodCache : IDisposable
{
    public const int Side = 5;
    private const int SlotCount = Side * Side;
    private const int TilePixels = 1024;
    private const double DefaultCellSizeMeters = 8000.0;

    private static readonly StringName ParamPages = "baked_lod_pages";
    private static readonly StringName ParamLookup = "baked_lod_lookup";
    private static readonly StringName ParamEnabled = "baked_lod_enabled";
    private static readonly StringName ParamCellSize = "baked_lod_cell_size";
    private static readonly StringName ParamOrigin = "baked_lod_origin";
    private static readonly StringName ParamFirstCell = "baked_lod_first_cell";

    private readonly Vector2I?[] _resident = new Vector2I?[SlotCount];
    private readonly byte[] _visible = new byte[SlotCount];
    private readonly byte[] _lookupScratch = new byte[SlotCount];
    private readonly Dictionary<Vector2I, string> _tileFiles = new();
    private readonly ConcurrentQueue<Vector2I> _workQueue = new();
    private readonly ConcurrentDictionary<Vector2I, byte> _inFlight = new();
    private readonly ConcurrentQueue<(Vector2I Cell, Image Image)> _readyQueue = new();
    private readonly AutoResetEvent _workSignal = new(false);

    private ShaderMaterial? _rockMaterial;
    private ShaderMaterial? _lowlandMaterial;
    private Texture2DArray? _pages;
    private ImageTexture? _lookup;
    private Image? _lookupImage;
    private Image.Format _pageFormat = Image.Format.Dxt1;
    private RenderOrigin? _origin;
    private double _cellSizeMeters = DefaultCellSizeMeters;
    private Vector2I _focusCell;
    private bool _hasFocus;
    private bool _enabled = true;
    private bool _catalogLoaded;
    private Thread? _worker;
    private volatile bool _stopping;

    public bool Enabled => _enabled && _tileFiles.Count > 0;

    public void Bind(ShaderMaterial rockMaterial, ShaderMaterial? lowlandMaterial, bool enabled)
    {
        _rockMaterial = rockMaterial;
        _lowlandMaterial = lowlandMaterial;
        EnsureCatalogLoaded();
        _enabled = enabled && _tileFiles.Count > 0 && DisplayServer.GetName() != "headless";
        if (!_enabled)
        {
            SetParam(ParamEnabled, 0.0f);
            return;
        }

        EnsureWorkerStarted();
        SetParam(ParamCellSize, (float)_cellSizeMeters);
        if (_origin is { } origin)
        {
            SetRenderOrigin(origin);
        }

        if (_pages is not null && _lookup is not null)
        {
            SetParam(ParamPages, _pages);
            SetParam(ParamLookup, _lookup);
            SetParam(ParamEnabled, 1.0f);
        }
        else
        {
            SetParam(ParamEnabled, 0.0f);
        }
    }

    public void Prewarm()
    {
        if (!_enabled)
        {
            return;
        }
        if (_pages is null)
        {
            CreateTextures();
        }
        while (_workQueue.TryDequeue(out Vector2I cell))
        {
            if (TryLoadTileImage(cell, out Image? img) && img is not null)
            {
                _readyQueue.Enqueue((cell, img));
            }
            else
            {
                _inFlight.TryRemove(cell, out _);
            }
        }
        var sw = System.Diagnostics.Stopwatch.StartNew();
        while (!_inFlight.IsEmpty && sw.ElapsedMilliseconds < 5000)
        {
            DrainCommits(SlotCount);
            if (!_inFlight.IsEmpty)
            {
                Thread.Sleep(5);
            }
        }
        DrainCommits(SlotCount);
    }

    public void SetRenderOrigin(RenderOrigin origin)
    {
        _origin = origin;
        if (!_enabled)
        {
            return;
        }

        SetParam(ParamOrigin, new Vector2((float)origin.East, (float)-origin.North));
    }

    public void SetFocus(double east, double north)
    {
        if (!_enabled)
        {
            return;
        }

        if (_hasFocus)
        {
            double halfCell = _cellSizeMeters * 0.5;
            double centerE = (_focusCell.X + 0.5) * _cellSizeMeters;
            double centerN = (_focusCell.Y + 0.5) * _cellSizeMeters;
            // 1.2 km deadband around the 8 km cell edge prevents circling aircraft from
            // thrash-evicting and re-decoding 5×1024px tiles while keeping >18.8 km coverage.
            const double focusHysteresisMeters = 1200.0;
            if (Math.Abs(east - centerE) < halfCell + focusHysteresisMeters
                && Math.Abs(north - centerN) < halfCell + focusHysteresisMeters)
            {
                return;
            }
        }

        var cell = new Vector2I(
            (int)Math.Floor(east / _cellSizeMeters),
            (int)Math.Floor(north / _cellSizeMeters));
        if (_hasFocus && cell == _focusCell)
        {
            return;
        }

        _focusCell = cell;
        _hasFocus = true;

        if (_pages is null)
        {
            CreateTextures();
        }

        Vector2I first = FirstCell();
        SetParam(ParamFirstCell, new Vector2(first.X, first.Y));

        bool lookupDirty = false;
        for (int s = 0; s < SlotCount; s++)
        {
            if (_resident[s] is { } existing && !InWindow(existing))
            {
                _resident[s] = null;
                _visible[s] = 0;
                lookupDirty = true;
            }
        }
        if (lookupDirty && _lookup is not null)
        {
            UpdateLookup();
        }

        for (int dy = 0; dy < Side; dy++)
        {
            for (int dx = 0; dx < Side; dx++)
            {
                var target = new Vector2I(first.X + dx, first.Y + dy);
                if (!_tileFiles.ContainsKey(target))
                {
                    continue;
                }
                int slot = Slot(target);
                if (_resident[slot] == target)
                {
                    continue;
                }
                if (_inFlight.TryAdd(target, 1))
                {
                    _workQueue.Enqueue(target);
                    _workSignal.Set();
                }
            }
        }
    }

    /// <summary>Commits up to maxCommits decoded tiles per frame to keep main-thread upload bounded.</summary>
    public void DrainCommits(int maxCommits = 1)
    {
        if (!_enabled || _pages is null || (maxCommits == 1 && StreamBudget.IsRebaseSuppressed))
        {
            return;
        }

        int committed = 0;
        while (committed < maxCommits && _readyQueue.TryDequeue(out var item))
        {
            _inFlight.TryRemove(item.Cell, out _);
            using Image img = item.Image;
            if (_hasFocus && InWindow(item.Cell))
            {
                int slot = Slot(item.Cell);
                _pages.UpdateLayer(img, slot);
                _resident[slot] = item.Cell;
                _visible[slot] = 255;
                if (_lookup is not null)
                {
                    UpdateLookup();
                }
                committed++;
            }
        }
    }

    public void Dispose()
    {
        _stopping = true;
        _workSignal.Set();
        _worker?.Join();
        _worker = null;
        while (_readyQueue.TryDequeue(out var pending))
        {
            pending.Image.Dispose();
        }
        _pages?.Dispose();
        _pages = null;
        _lookup?.Dispose();
        _lookup = null;
        _lookupImage?.Dispose();
        _lookupImage = null;
        _workSignal.Dispose();
    }

    private void EnsureCatalogLoaded()
    {
        if (_catalogLoaded)
        {
            return;
        }
        _catalogLoaded = true;

        string? baseDir = null;
        string? manifestPath = null;
        foreach (string dir in new[] { "user://terrain/baked-lod-1944", "res://assets/terrain/baked-lod-1944" })
        {
            string mp = $"{dir}/manifest.json";
            if (FileAccess.FileExists(mp))
            {
                baseDir = dir;
                manifestPath = mp;
                break;
            }
        }
        if (baseDir is null || manifestPath is null)
        {
            return;
        }

        try
        {
            using JsonDocument doc = JsonDocument.Parse(FileAccess.GetFileAsString(manifestPath));
            JsonElement root = doc.RootElement;
            if (root.TryGetProperty("cellSizeMeters", out JsonElement csProp) && csProp.TryGetDouble(out double cs) && cs > 100.0)
            {
                _cellSizeMeters = cs;
            }
            if (root.TryGetProperty("tiles", out JsonElement tilesProp) && tilesProp.ValueKind == JsonValueKind.Array)
            {
                foreach (JsonElement item in tilesProp.EnumerateArray())
                {
                    int bx = item.GetProperty("bx").GetInt32();
                    int by = item.GetProperty("by").GetInt32();
                    string rel = item.GetProperty("file").GetString() ?? "";
                    if (rel.Length > 0)
                    {
                        _tileFiles[new Vector2I(bx, by)] = $"{baseDir}/{rel}";
                    }
                }
            }
            GD.Print($"Terrain: baked distant-LOD urban catalog loaded ({_tileFiles.Count} tiles @ {_cellSizeMeters:F0} m)");
        }
        catch (Exception error)
        {
            GD.PushWarning($"Terrain: failed to read {manifestPath}: {error.Message}");
            _tileFiles.Clear();
        }
    }

    private void EnsureWorkerStarted()
    {
        if (_worker is not null)
        {
            return;
        }
        _stopping = false;
        _worker = new Thread(WorkerLoop)
        {
            IsBackground = true,
            Name = "BakedUrbanLodWorker",
        };
        _worker.Start();
    }

    private bool TryLoadTileImage(Vector2I cell, out Image? image)
    {
        image = null;
        if (!_tileFiles.TryGetValue(cell, out string? path))
        {
            return false;
        }
        byte[] jpgBytes = FileAccess.GetFileAsBytes(path);
        if (jpgBytes.Length == 0)
        {
            return false;
        }
        var img = new Image();
        if (img.LoadJpgFromBuffer(jpgBytes) != Error.Ok)
        {
            img.Dispose();
            return false;
        }
        if (img.GetWidth() != TilePixels || img.GetHeight() != TilePixels)
        {
            img.Resize(TilePixels, TilePixels, Image.Interpolation.Bilinear);
        }
        if (img.GetFormat() != Image.Format.Rgb8)
        {
            img.Convert(Image.Format.Rgb8);
        }
        img.GenerateMipmaps();
        if (_pageFormat == Image.Format.Dxt1)
        {
            Error compErr = img.Compress(Image.CompressMode.S3Tc);
            if (compErr != Error.Ok || img.GetFormat() != Image.Format.Dxt1)
            {
                img.Dispose();
                return false;
            }
        }
        image = img;
        return true;
    }

    private void WorkerLoop()
    {
        while (!_stopping)
        {
            while (!_stopping && _workQueue.TryDequeue(out Vector2I cell))
            {
                if (_hasFocus && !InWindow(cell))
                {
                    _inFlight.TryRemove(cell, out _);
                    continue;
                }
                if (TryLoadTileImage(cell, out Image? img) && img is not null)
                {
                    _readyQueue.Enqueue((cell, img));
                }
                else
                {
                    _inFlight.TryRemove(cell, out _);
                }
            }
            if (!_stopping)
            {
                _workSignal.WaitOne(250);
            }
        }
    }

    private Vector2I FirstCell() => new(
        _focusCell.X - Side / 2,
        _focusCell.Y - Side / 2);

    private bool InWindow(Vector2I cell)
    {
        Vector2I offset = cell - FirstCell();
        return offset.X >= 0 && offset.X < Side && offset.Y >= 0 && offset.Y < Side;
    }

    private static int Slot(Vector2I cell) =>
        Mathf.PosMod(cell.Y, Side) * Side + Mathf.PosMod(cell.X, Side);

    private bool CreateTextures()
    {
        if (_pages is not null)
        {
            return true;
        }

        using var empty = Image.CreateEmpty(TilePixels, TilePixels, false, Image.Format.Rgb8);
        empty.GenerateMipmaps();
        _pageFormat = empty.Compress(Image.CompressMode.S3Tc) == Error.Ok && empty.GetFormat() == Image.Format.Dxt1
            ? Image.Format.Dxt1
            : Image.Format.Rgb8;

        var layers = new Godot.Collections.Array<Image>();
        for (int i = 0; i < SlotCount; i++)
        {
            layers.Add(empty);
        }

        var pages = new Texture2DArray();
        Error error = pages.CreateFromImages(layers);
        if (error != Error.Ok)
        {
            GD.PushWarning($"Terrain: cannot allocate baked LOD Texture2DArray ({error}).");
            pages.Dispose();
            return false;
        }

        _pages = pages;
        _lookupImage = Image.CreateEmpty(Side, Side, false, Image.Format.R8);
        _lookup = ImageTexture.CreateFromImage(_lookupImage);
        SetParam(ParamPages, _pages);
        SetParam(ParamLookup, _lookup);
        SetParam(ParamCellSize, (float)_cellSizeMeters);
        if (_origin is { } origin)
        {
            SetRenderOrigin(origin);
        }
        SetParam(ParamEnabled, 1.0f);
        UpdateLookup();
        return true;
    }

    private void UpdateLookup()
    {
        if (_lookupImage is null || _lookup is null)
        {
            return;
        }

        Buffer.BlockCopy(_visible, 0, _lookupScratch, 0, SlotCount);
        _lookupImage.SetData(Side, Side, false, Image.Format.R8, _lookupScratch);
        _lookup.Update(_lookupImage);
    }

    private void SetParam(StringName name, Variant value)
    {
        _rockMaterial?.SetShaderParameter(name, value);
        _lowlandMaterial?.SetShaderParameter(name, value);
    }
}
