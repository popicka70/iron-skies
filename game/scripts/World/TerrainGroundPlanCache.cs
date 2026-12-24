using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Ground plans (gardens, yards, pavements; spec 0077) of the structure cells around the camera, for the
/// terrain shader. One worker thread draws the nearest missing plan, the main thread sends at most one
/// finished picture a frame to the graphics card. Plans fade in, so a late one does not jump.
/// </summary>
internal sealed class TerrainGroundPlanCache
{
    private const int KeepCells = 14; // cell data further away than this is let go
    private const double FadeSeconds = 0.8;

    private static readonly StringName ParamPages = "ground_plan_pages";
    private static readonly StringName ParamCover = "ground_plan_cover";
    private static readonly StringName ParamLookup = "ground_plan_lookup";
    private static readonly StringName ParamFirst = "ground_plan_first_cell";
    private static readonly StringName ParamSide = "ground_plan_side";

    private sealed class Picture : IDisposable
    {
        public Vector2I Cell;
        public int Generation;
        public Image? Colour;
        public Image? Cover;

        public void Dispose()
        {
            Colour?.Dispose();
            Cover?.Dispose();
        }
    }

    private readonly object _lock = new();
    private readonly Dictionary<Vector2I, StructureCell.Data> _cells = new();
    private readonly HashSet<Vector2I> _drawn = new(); // finished, empty or being drawn
    private readonly ConcurrentQueue<Picture> _finished = new();
    private readonly AutoResetEvent _wake = new(false);
    private readonly List<Vector2I> _scratch = new();
    private ShaderMaterial? _rock;
    private ShaderMaterial? _lowland;
    private Texture2DArray? _pages;
    private Texture2DArray? _covers;
    private ImageTexture? _lookup;
    private Image? _lookupImage;
    private byte[] _lookupBytes = Array.Empty<byte>();
    private Vector2I?[] _resident = Array.Empty<Vector2I?>();
    private float[] _weight = Array.Empty<float>();
    private Thread? _worker;
    private Vector2I _focus;
    private double _focusEast, _focusNorth;
    private double _cellSize = 2000.0;
    private int _side;
    private int _size;
    private int _generation;
    private bool _hasFocus;
    private bool _fading;
    private volatile bool _stop;
    private long _lastTick;
    private int _drawnCount;
    private double _drawnMs;
    private double _worstUploadMs;

    /// <summary>False on Low and without a window.</summary>
    public bool Active => _side > 0;

    public void Bind(ShaderMaterial rock, ShaderMaterial? lowland)
    {
        _rock = rock;
        _lowland = lowland;
        ShowTextures();
    }

    /// <summary>Medium has half the resolution, Low has no plans.</summary>
    public void SetQuality(GraphicsQualityPreset preset)
    {
        (int side, int size) = preset switch
        {
            GraphicsQualityPreset.Low => (0, 0),
            GraphicsQualityPreset.Medium => (5, 1024),
            _ => (7, 2048),
        };
        if (DisplayServer.GetName() == "headless")
        {
            side = 0;
        }

        if (side == _side && size == _size)
        {
            return;
        }

        lock (_lock)
        {
            _side = side;
            _size = size;
            _generation++;
            _drawn.Clear();
        }

        FreeTextures();
        if (side > 0)
        {
            CreateTextures();
            StartWorker();
            _wake.Set();
        }

        ShowTextures();
    }

    public void SetCellSize(double metres) => _cellSize = metres;

    public void AddCell(int x, int y, StructureCell.Data? data)
    {
        if (data is null || DisplayServer.GetName() == "headless")
        {
            return;
        }

        lock (_lock)
        {
            _cells[new Vector2I(x, y)] = data;
        }

        _wake.Set();
    }

    public void SetFocus(double east, double north)
    {
        _focusEast = east;
        _focusNorth = north;
        var cell = new Vector2I((int)Math.Floor(east / _cellSize), (int)Math.Floor(north / _cellSize));
        if (_hasFocus && cell == _focus)
        {
            return;
        }

        lock (_lock)
        {
            _focus = cell;
            _hasFocus = true;
            _scratch.Clear();
            foreach (Vector2I key in _cells.Keys)
            {
                if (Math.Abs(key.X - cell.X) > KeepCells || Math.Abs(key.Y - cell.Y) > KeepCells)
                {
                    _scratch.Add(key);
                }
            }

            foreach (Vector2I key in _scratch)
            {
                _cells.Remove(key);
            }

            _drawn.RemoveWhere(key => !InWindow(key));
        }

        for (int i = 0; i < _resident.Length; i++)
        {
            if (_resident[i] is { } old && !InWindow(old))
            {
                _resident[i] = null;
                _weight[i] = 0f;
            }
        }

        UpdateLookup();
        _wake.Set();
    }

    /// <summary>Main thread, once a frame.</summary>
    public void Tick()
    {
        long now = Stopwatch.GetTimestamp();
        double seconds = _lastTick == 0 ? 0.0 : Math.Min(Stopwatch.GetElapsedTime(_lastTick, now).TotalSeconds, 0.1);
        _lastTick = now;
        if (_side == 0)
        {
            return;
        }

        if (_finished.TryDequeue(out Picture? picture))
        {
            using (picture)
            {
                if (picture.Generation == _generation && InWindow(picture.Cell))
                {
                    int slot = Slot(picture.Cell);
                    _pages!.UpdateLayer(picture.Colour, slot);
                    _covers!.UpdateLayer(picture.Cover, slot);
                    _resident[slot] = picture.Cell;
                    _weight[slot] = 0f;
                    _fading = true;
                    _worstUploadMs = Math.Max(_worstUploadMs, Stopwatch.GetElapsedTime(now).TotalMilliseconds);
                }
            }
        }

        if (!_fading)
        {
            return;
        }

        _fading = false;
        for (int i = 0; i < _weight.Length; i++)
        {
            if (_resident[i] is not null && _weight[i] < 1f)
            {
                _weight[i] = Math.Min(1f, _weight[i] + (float)(seconds / FadeSeconds));
                _fading |= _weight[i] < 1f;
            }
        }

        UpdateLookup();
    }

    private string Report() => $"ground plans: {_drawnCount} drawn, {(_drawnCount > 0 ? _drawnMs / _drawnCount : 0):0} ms each "
        + $"on the worker, slowest upload {_worstUploadMs:0.00} ms";

    public void Shutdown()
    {
        _stop = true;
        _wake.Set();
        _worker?.Join(2000);
        if (_drawnCount > 0)
        {
            GD.Print($"[terrain] {Report()}");
        }

        while (_finished.TryDequeue(out Picture? picture))
        {
            picture.Dispose();
        }

        FreeTextures();
    }

    // --- worker --------------------------------------------------------------------------------------

    private void StartWorker()
    {
        if (_worker is null)
        {
            _worker = new Thread(Work)
            {
                IsBackground = true, Name = "ground-plans", Priority = System.Threading.ThreadPriority.BelowNormal,
            };
            _worker.Start();
        }
    }

    private void Work()
    {
        GroundPlanComposer? composer = null;
        byte[] colour = Array.Empty<byte>();
        var cover = new byte[GroundPlanComposer.CoverByteLength];
        while (!_stop)
        {
            if (_finished.Count > 2 || !TakeNearest(out Vector2I cell, out StructureCell.Data? data, out int size, out int generation))
            {
                _wake.WaitOne(_finished.IsEmpty ? 500 : 5);
                continue;
            }

            try
            {
                if (composer?.Size != size)
                {
                    composer = new GroundPlanComposer(size);
                    colour = new byte[composer.ColourByteLength];
                }

                long start = Stopwatch.GetTimestamp();
                if (!composer.Compose(data!, _cellSize, colour, cover))
                {
                    continue;
                }

                _drawnMs += Stopwatch.GetElapsedTime(start).TotalMilliseconds;
                _drawnCount++;
                _finished.Enqueue(new Picture
                {
                    Cell = cell,
                    Generation = generation,
                    Colour = Image.CreateFromData(size, size, true, Image.Format.Dxt1, colour),
                    Cover = Image.CreateFromData(GroundPlanComposer.CoverSize, GroundPlanComposer.CoverSize, true,
                        Image.Format.R8, cover),
                });
            }
            catch (Exception error)
            {
                GD.PushError($"Ground plan of cell {cell} failed: {error}");
            }
        }
    }

    private bool TakeNearest(out Vector2I cell, out StructureCell.Data? data, out int size, out int generation)
    {
        lock (_lock)
        {
            (cell, data, size, generation) = (default, null, _size, _generation);
            if (_side == 0 || !_hasFocus)
            {
                return false;
            }

            double best = double.MaxValue;
            foreach ((Vector2I key, StructureCell.Data value) in _cells)
            {
                if (!InWindow(key) || _drawn.Contains(key))
                {
                    continue;
                }

                double e = (key.X + 0.5) * _cellSize - _focusEast, n = (key.Y + 0.5) * _cellSize - _focusNorth;
                if (e * e + n * n < best)
                {
                    (best, cell, data) = (e * e + n * n, key, value);
                }
            }

            return data is not null && _drawn.Add(cell);
        }
    }

    // --- textures ------------------------------------------------------------------------------------

    private Vector2I First() => new(_focus.X - _side / 2, _focus.Y - _side / 2);

    private bool InWindow(Vector2I cell) =>
        Math.Abs(cell.X - _focus.X) <= _side / 2 && Math.Abs(cell.Y - _focus.Y) <= _side / 2;

    private int Slot(Vector2I cell) => Mathf.PosMod(cell.Y, _side) * _side + Mathf.PosMod(cell.X, _side);

    private void CreateTextures()
    {
        int count = _side * _side;
        _resident = new Vector2I?[count];
        _weight = new float[count];
        _lookupBytes = new byte[count];
        using Image colour = Image.CreateFromData(_size, _size, true, Image.Format.Dxt1,
            new byte[GroundPlanComposer.Bc1MipBytes(_size)]);
        using Image cover = Image.CreateEmpty(GroundPlanComposer.CoverSize, GroundPlanComposer.CoverSize, true, Image.Format.R8);
        _pages = Array(colour, count);
        _covers = Array(cover, count);
        _lookupImage = Image.CreateEmpty(_side, _side, false, Image.Format.R8);
        _lookup = ImageTexture.CreateFromImage(_lookupImage);

        static Texture2DArray Array(Image image, int count)
        {
            var layers = new Godot.Collections.Array<Image>();
            for (int i = 0; i < count; i++)
            {
                layers.Add(image);
            }

            var texture = new Texture2DArray();
            Error error = texture.CreateFromImages(layers);
            if (error != Error.Ok)
            {
                GD.PushError($"Ground plans: cannot create the pages ({error}).");
            }

            return texture;
        }
    }

    private void FreeTextures()
    {
        _pages?.Dispose();
        _covers?.Dispose();
        _lookup?.Dispose();
        _lookupImage?.Dispose();
        (_pages, _covers, _lookup, _lookupImage) = (null, null, null, null);
        _resident = Array.Empty<Vector2I?>();
        _weight = Array.Empty<float>();
    }

    private void ShowTextures()
    {
        SetParam(ParamSide, _side);
        if (_side == 0 || _pages is null)
        {
            return;
        }

        SetParam(ParamPages, _pages);
        SetParam(ParamCover, _covers!);
        SetParam(ParamLookup, _lookup!);
        UpdateLookup();
    }

    private void UpdateLookup()
    {
        if (_lookup is null || _lookupImage is null)
        {
            return;
        }

        for (int i = 0; i < _weight.Length; i++)
        {
            _lookupBytes[i] = (byte)(_weight[i] * 255f);
        }

        _lookupImage.SetData(_side, _side, false, Image.Format.R8, _lookupBytes);
        _lookup.Update(_lookupImage);
        SetParam(ParamFirst, (Vector2)First());
    }

    private void SetParam(StringName name, Variant value)
    {
        _rock?.SetShaderParameter(name, value);
        _lowland?.SetShaderParameter(name, value);
    }
}
