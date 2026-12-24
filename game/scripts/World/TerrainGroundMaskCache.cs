using System;
using System.Collections.Concurrent;
using System.Threading;
using Godot;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Sliding 7×7 grid of mipmapped 512×512 RGBA8 structure/road/urban ground mask pages
/// (Spec 0045 B2-W2). Mirrors <see cref="FarWaterMask"/> with a zero-alloc buffer pool
/// so worker-thread rasterization and main-thread <see cref="Texture2DArray.UpdateLayer"/>
/// commits allocate zero steady-state managed heap/LOH.
/// </summary>
internal sealed class TerrainGroundMaskCache
{
    public const int Side = 7; // 7 x 7 cells around focus (= 14 km x 14 km at 2 km cellSize)
    private const int SlotCount = Side * Side;
    private const int Size = GroundSurfaceMaskRasterizer.MaskSize;
    private const int MaxPooledMipBuffers = 8;

    private static readonly StringName ParamPages = "ground_mask_pages";
    private static readonly StringName ParamLookup = "ground_mask_lookup";
    private static readonly StringName ParamEnabled = "ground_mask_enabled";
    private static readonly StringName ParamCellSize = "ground_mask_cell_size";
    private static readonly StringName ParamOrigin = "ground_mask_origin";
    private static readonly StringName ParamFirstCell = "ground_mask_first_cell";

    private readonly Vector2I?[] _resident = new Vector2I?[SlotCount];
    private readonly byte[] _visible = new byte[SlotCount];
    private readonly byte[] _lookupScratch = new byte[SlotCount];
    private readonly ConcurrentBag<byte[]> _bufferPool = new();
    private int _pooledCount;

    private ShaderMaterial? _rockMaterial;
    private ShaderMaterial? _lowlandMaterial;
    private Texture2DArray? _pages;
    private ImageTexture? _lookup;
    private Image? _lookupImage;
    private RenderOrigin? _origin;
    private double _cellSizeMeters = 2000.0;
    private Vector2I _focusCell;
    private bool _hasFocus;
    private bool _enabled = true;

    public bool Enabled => _enabled;

    /// <summary>Gardens, yards and pavements in the same cells (spec 0077).</summary>
    public TerrainGroundPlanCache Plans { get; } = new();

    public void Bind(ShaderMaterial rockMaterial, ShaderMaterial? lowlandMaterial, bool enabled)
    {
        _rockMaterial = rockMaterial;
        _lowlandMaterial = lowlandMaterial;
        Plans.Bind(rockMaterial, lowlandMaterial);
        _enabled = enabled && DisplayServer.GetName() != "headless";
        if (!_enabled)
        {
            SetParam(ParamEnabled, 0.0f);
            return;
        }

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

    public void SetCellSize(double cellSizeMeters)
    {
        if (cellSizeMeters <= 0.0 || Math.Abs(cellSizeMeters - _cellSizeMeters) < 1e-3)
        {
            return;
        }

        _cellSizeMeters = cellSizeMeters;
        Plans.SetCellSize(cellSizeMeters);
        if (_enabled)
        {
            SetParam(ParamCellSize, (float)_cellSizeMeters);
        }
    }

    public void Prewarm()
    {
        if (_enabled && _pages is null)
        {
            CreateTextures();
        }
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

        Plans.SetFocus(east, north);
        var cell = new Vector2I(
            (int)Math.Floor(east / _cellSizeMeters),
            (int)Math.Floor(north / _cellSizeMeters));
        if (_hasFocus && cell == _focusCell)
        {
            return;
        }

        _hasFocus = true;
        _focusCell = cell;
        if (_lookup is not null)
        {
            UpdateLookup();
        }
    }

    public byte[] RentMipBuffer()
    {
        if (_bufferPool.TryTake(out byte[]? buffer))
        {
            Interlocked.Decrement(ref _pooledCount);
            return buffer;
        }

        return new byte[GroundSurfaceMaskRasterizer.FullMipByteLength];
    }

    public void ReturnMipBuffer(byte[]? buffer)
    {
        if (buffer is null || buffer.Length != GroundSurfaceMaskRasterizer.FullMipByteLength)
        {
            return;
        }

        if (Volatile.Read(ref _pooledCount) >= MaxPooledMipBuffers)
        {
            return;
        }

        if (Interlocked.Increment(ref _pooledCount) <= MaxPooledMipBuffers)
        {
            _bufferPool.Add(buffer);
        }
        else
        {
            Interlocked.Decrement(ref _pooledCount);
        }
    }

    public void CommitCellMask(int cellX, int cellY, byte[]? mipBytes)
    {
        if (!_enabled || mipBytes is null)
        {
            return;
        }

        var cell = new Vector2I(cellX, cellY);
        if (_hasFocus && !InWindow(cell))
        {
            return;
        }

        if (_pages is null && !CreateTextures())
        {
            return;
        }

        int slot = Slot(cell);
        using var img = Image.CreateFromData(Size, Size, true, Image.Format.Rgba8, mipBytes);
        _pages!.UpdateLayer(img, slot);
        _resident[slot] = cell;
        _visible[slot] = 255;
        if (_lookup is not null)
        {
            UpdateLookup();
        }
    }

    public void EvictCellMask(int cellX, int cellY)
    {
        if (!_enabled)
        {
            return;
        }

        var cell = new Vector2I(cellX, cellY);
        int slot = Slot(cell);
        if (_resident[slot] == cell)
        {
            _resident[slot] = null;
            _visible[slot] = 0;
            if (_lookup is not null)
            {
                UpdateLookup();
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

        using var empty = Image.CreateEmpty(Size, Size, true, Image.Format.Rgba8);
        var layers = new Godot.Collections.Array<Image>();
        for (int i = 0; i < SlotCount; i++)
        {
            layers.Add(empty);
        }

        var pages = new Texture2DArray();
        Error error = pages.CreateFromImages(layers);
        if (error != Error.Ok)
        {
            GD.PushWarning($"Terrain: cannot allocate ground mask Texture2DArray ({error}).");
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

        UpdateLookup();
        SetParam(ParamEnabled, 1.0f);
        return true;
    }

    private void UpdateLookup()
    {
        if (_lookup is null || _lookupImage is null)
        {
            return;
        }

        Vector2I first = FirstCell();
        Array.Clear(_lookupScratch, 0, SlotCount);
        for (int i = 0; i < SlotCount; i++)
        {
            if (_resident[i] is { } p && (!_hasFocus || InWindow(p)))
            {
                _lookupScratch[i] = _visible[i];
            }
        }

        _lookupImage.SetData(Side, Side, false, Image.Format.R8, _lookupScratch);
        _lookup.Update(_lookupImage);
        SetParam(ParamFirstCell, (Vector2)first);
    }

    private void SetParam(StringName name, Variant value)
    {
        _rockMaterial?.SetShaderParameter(name, value);
        _lowlandMaterial?.SetShaderParameter(name, value);
    }
}
