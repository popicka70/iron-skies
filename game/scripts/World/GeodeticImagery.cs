using System;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using static IronSkies.Game.World.GeodeticTerrain;
using FileAccess = Godot.FileAccess;
using Key = IronSkies.Game.World.GeodeticTerrain.Key;

namespace IronSkies.Game.World;

internal sealed class GeodeticImagery(GeodeticTerrain terrain, ShaderMaterial material, ShaderMaterial? lowlandMaterial = null) : IDisposable
{
    private sealed record Layer(Image Image, Vector4 Rect, int PageCount) : IDisposable
    {
        public void Dispose() => Image.Dispose();
    }

    private sealed record DetailAtlas(
        GeodeticDetailGrid.Corner Corner, Image? Image, Vector4 Rect, int Mask, int PageCount) : IDisposable
    {
        public void Dispose() => Image?.Dispose();
    }

    private sealed record Atlas(Key Center, Layer Wide, Layer Near, DetailAtlas? Detail) : IDisposable
    {
        public void Dispose()
        {
            Wide.Dispose();
            Near.Dispose();
            Detail?.Dispose();
        }
    }

    private readonly CancellationTokenSource _stop = new();
    private readonly string? _detailDirectory = ResolveDetailDirectory(terrain.Directory);
    private Key? _focus, _applied;
    private Key? _requested;
    private GeodeticDetailGrid.Corner? _detailFocus, _detailApplied, _detailRequested;
    private Task<Atlas?>? _pending;
    private Task<DetailAtlas?>? _detailPending;
    private ImageTexture? _wideTexture, _nearTexture, _detailTexture;
    private int _widePages, _nearPages, _detailPages;
    private long _textureBytes, _detailTextureBytes;

    internal bool HasPending => _pending is not null || _detailPending is not null;

    internal string Residency => FormattableString.Invariant(
        $"ortho pages near/wide/detail={_nearPages}/{_widePages}/{_detailPages} mipMiB={(_textureBytes + _detailTextureBytes) / 1048576d:F2}");

    private static string? ResolveDetailDirectory(string terrainDirectory)
    {
        string[] candidates =
        {
            "user://terrain/europe-geodetic-detail-1944/rgb3600",
            "res://assets/terrain/europe-geodetic-detail-1944/rgb3600",
            $"{terrainDirectory}/rgb3600",
        };
        foreach (string dir in candidates)
        {
            if (DirAccess.DirExistsAbsolute(dir))
                return dir;
        }
        return null;
    }

    internal void SetFocus(double east, double north, bool immediate)
    {
        var p = terrain.AtGrid(east, north);
        _focus = PageAt(p);
        _detailFocus = _detailDirectory is null
            ? null
            : GeodeticDetailGrid.NearestCorner(
                p.Longitude / GlobeGeodesy.Degrees, p.Latitude / GlobeGeodesy.Degrees);
        if (immediate && (_focus != _applied || _detailFocus != _detailApplied))
        {
            if (_focus != _applied)
            {
                using var atlas = Load(_focus.Value, _detailFocus, prefetch: false);
                if (atlas is not null)
                    Apply(atlas);
            }
            else if (_detailFocus is { } detailCorner)
            {
                using var detail = LoadDetail(detailCorner);
                if (detail is not null)
                    ApplyDetail(detail);
            }
        }
    }

    internal void Update()
    {
        if (_pending?.IsCompleted == true)
        {
            var completed = _pending;
            _pending = null;
            try
            {
                using var atlas = completed.GetAwaiter().GetResult();
                if (atlas is not null && (atlas.Center == _focus || _applied is null))
                    Apply(atlas);
            }
            catch (Exception error) when (error is System.IO.IOException or System.IO.InvalidDataException)
            {
                GD.PushError($"[geodetic] page update failed at {_requested}: {error.Message}");
            }
        }
        if (_detailPending?.IsCompleted == true)
        {
            var completed = _detailPending;
            _detailPending = null;
            try
            {
                using var detail = completed.GetAwaiter().GetResult();
                if (detail is not null && (detail.Corner == _detailFocus || _detailApplied is null))
                    ApplyDetail(detail);
            }
            catch (Exception error) when (error is System.IO.IOException or System.IO.InvalidDataException)
            {
                GD.PushError($"[geodetic] detail update failed at {_detailRequested}: {error.Message}");
            }
        }
        if (_pending is null && _focus is { } focus && focus != _applied && focus != _requested)
        {
            _requested = focus;
            GeodeticDetailGrid.Corner? detail = _detailFocus;
            _detailRequested = detail;
            _pending = Task.Run(() => Load(focus, detail, prefetch: true));
        }
        else if (_pending is null && _detailPending is null
                 && _detailFocus is { } detailCorner
                 && detailCorner != _detailApplied && detailCorner != _detailRequested)
        {
            _detailRequested = detailCorner;
            _detailPending = Task.Run(() => LoadDetail(detailCorner));
        }
    }

    private Atlas? Load(Key center, GeodeticDetailGrid.Corner? detailCorner, bool prefetch)
    {
        if (prefetch)
            terrain.Prefetch(center, _stop.Token);
        Layer? wide = LoadLayer(center, 225, 8, 4);
        if (wide is null)
            return null;
        Layer? near = null;
        DetailAtlas? detail = null;
        try
        {
            near = LoadLayer(center, 900, 1, 1);
            if (near is null)
                return null;
            if (detailCorner is { } corner)
                detail = LoadDetail(corner);
            var result = new Atlas(center, wide, near, detail);
            wide = null;
            near = null;
            detail = null;
            return result;
        }
        finally
        {
            wide?.Dispose();
            near?.Dispose();
            detail?.Dispose();
        }
    }

    private DetailAtlas? LoadDetail(GeodeticDetailGrid.Corner corner)
    {
        if (_detailDirectory is null)
            return null;
        (float west, float negNorth, float width, float height) =
            GeodeticDetailGrid.WindowShaderRect(corner);
        var rect = new Vector4(west, negNorth, width, height);
        int side = GeodeticDetailGrid.WindowSide;
        var pages = new Image?[side * side];
        Image? atlas = null;
        try
        {
            Parallel.For(0, side * side, idx =>
            {
                if (_stop.IsCancellationRequested)
                    return;
                int col = idx % side;
                int row = idx / side;
                GeodeticDetailGrid.Cell cell = GeodeticDetailGrid.WindowCell(corner, col, row);
                string path = $"{_detailDirectory}/{cell.FileName}";
                if (!FileAccess.FileExists(path))
                    return;
                byte[] bytes = ReadFileBytes(path);
                var page = new Image();
                if (bytes.Length == 0 || page.LoadJpgFromBuffer(bytes) != Error.Ok ||
                    page.GetWidth() != GeodeticDetailGrid.PagePixels ||
                    page.GetHeight() != GeodeticDetailGrid.PagePixels)
                {
                    page.Dispose();
                    GD.PushWarning($"[geodetic] ignoring invalid detail ortho page: {path}");
                    return;
                }
                pages[idx] = page;
            });

            if (_stop.IsCancellationRequested)
                return null;

            int mask = 0;
            int count = 0;
            var srcRect = new Rect2I(0, 0, GeodeticDetailGrid.PagePixels, GeodeticDetailGrid.PagePixels);
            for (int row = 0; row < side; row++)
            for (int col = 0; col < side; col++)
            {
                if (pages[row * side + col] is not { } page)
                    continue;
                atlas ??= Image.CreateEmpty(
                    GeodeticDetailGrid.AtlasPixels, GeodeticDetailGrid.AtlasPixels,
                    false, Image.Format.Rgb8);
                atlas.BlitRect(page, srcRect, new Vector2I(
                    col * GeodeticDetailGrid.PagePixels, row * GeodeticDetailGrid.PagePixels));
                mask |= GeodeticDetailGrid.CellBit(col, row);
                count++;
            }
            if (atlas is null)
                return new DetailAtlas(corner, null, rect, 0, 0);
            atlas.GenerateMipmaps();
            var result = new DetailAtlas(corner, atlas, rect, mask, count);
            atlas = null;
            return result;
        }
        finally
        {
            foreach (Image? page in pages)
                page?.Dispose();
            atlas?.Dispose();
        }
    }

    private Layer? LoadLayer(Key center, int pixels, int halfX, int halfY)
    {
        int west = center.West - halfX, north = center.South + halfY + 1;
        int width = 2 * halfX + 1, height = 2 * halfY + 1;
        int total = width * height;
        var pages = new Image?[total];
        var invalidPaths = new string?[total];
        Image? atlas = Image.CreateEmpty(width * pixels, height * pixels, false, Image.Format.Rgba8);
        try
        {
            Parallel.For(0, total, idx =>
            {
                if (_stop.IsCancellationRequested)
                    return;
                int i = idx % width;
                int j = idx / width;
                var key = new Key(west + i, north - j - 1);
                if (!terrain.Extent.Contains(key))
                    return;
                string path = $"{terrain.Directory}/rgb{pixels}/{key.West}_{key.South}.bin";
                byte[] bytes = ReadFileBytes(path);
                var page = new Image();
                if (bytes.Length == 0 || page.LoadPngFromBuffer(bytes) != Error.Ok ||
                    page.GetWidth() != pixels || page.GetHeight() != pixels)
                {
                    page.Dispose();
                    invalidPaths[idx] = path;
                    return;
                }
                pages[idx] = page;
            });

            if (_stop.IsCancellationRequested)
                return null;

            for (int idx = 0; idx < total; idx++)
            {
                if (invalidPaths[idx] is { } badPath)
                    throw new System.IO.InvalidDataException($"Missing or invalid geodetic imagery page: {badPath}");
            }

            int count = 0;
            var rect = new Rect2I(0, 0, pixels, pixels);
            for (int j = 0; j < height; j++)
            for (int i = 0; i < width; i++)
            {
                if (pages[j * width + i] is not { } page)
                    continue;
                atlas.BlitRect(page, rect, new Vector2I(i * pixels, j * pixels));
                count++;
            }
            atlas.GenerateMipmaps();
            var result = new Layer(atlas, new Vector4(west, -north, width, height), count);
            atlas = null;
            return result;
        }
        finally
        {
            foreach (Image? page in pages)
                page?.Dispose();
            atlas?.Dispose();
        }
    }

    private static byte[] ReadFileBytes(string path)
    {
        string global = ProjectSettings.GlobalizePath(path);
        if (!string.IsNullOrEmpty(global)
            && !global.StartsWith("res://", StringComparison.Ordinal)
            && System.IO.File.Exists(global))
        {
            return System.IO.File.ReadAllBytes(global);
        }

        return FileAccess.GetFileAsBytes(path);
    }

    private void Apply(Atlas atlas)
    {
        _wideTexture = Upload(_wideTexture, atlas.Wide.Image);
        _nearTexture = Upload(_nearTexture, atlas.Near.Image);
        _applied = atlas.Center;
        _widePages = atlas.Wide.PageCount;
        _nearPages = atlas.Near.PageCount;
        _textureBytes = atlas.Wide.Image.GetDataSize() + atlas.Near.Image.GetDataSize();
        SetShaderParam("geo_wide_tex", _wideTexture);
        SetShaderParam("geo_near_tex", _nearTexture);
        SetShaderParam("geo_wide_rect", atlas.Wide.Rect);
        SetShaderParam("geo_near_rect", atlas.Near.Rect);
        if (atlas.Detail is { } detail)
            ApplyDetail(detail, log: false);
        GD.Print($"[geodetic] {atlas.Center.West},{atlas.Center.South} {Residency}; {terrain.Residency}");
    }

    private void ApplyDetail(DetailAtlas detail, bool log = true)
    {
        _detailApplied = detail.Corner;
        _detailPages = detail.PageCount;
        if (detail.Image is null || detail.Mask == 0)
        {
            _detailTextureBytes = 0;
            SetShaderParam("geo_detail_enabled", false);
            SetShaderParam("geo_detail_mask", 0);
            if (log)
                GD.Print($"[geodetic] detail off at {detail.Corner.EastHalfDeg * 0.5:0.0},{detail.Corner.NorthHalfDeg * 0.5:0.0}");
            return;
        }

        _detailTexture = Upload(_detailTexture, detail.Image);
        _detailTextureBytes = detail.Image.GetDataSize();
        SetShaderParam("geo_detail_tex", _detailTexture);
        SetShaderParam("geo_detail_rect", detail.Rect);
        SetShaderParam("geo_detail_mask", detail.Mask);
        SetShaderParam("geo_detail_enabled", true);
        if (log)
            GD.Print($"[geodetic] detail {detail.Corner.EastHalfDeg * 0.5:0.0},{detail.Corner.NorthHalfDeg * 0.5:0.0} {Residency}");
    }

    private void SetShaderParam(StringName name, Variant value)
    {
        material.SetShaderParameter(name, value);
        lowlandMaterial?.SetShaderParameter(name, value);
    }

    private static ImageTexture Upload(ImageTexture? texture, Image image)
    {
        if (texture is null)
            return ImageTexture.CreateFromImage(image);
        texture.Update(image);
        return texture;
    }

    public void Dispose()
    {
        _stop.Cancel();
        try
        {
            using var abandoned = _pending?.GetAwaiter().GetResult();
            using var abandonedDetail = _detailPending?.GetAwaiter().GetResult();
        }
        catch (Exception error) when (error is System.IO.IOException or System.IO.InvalidDataException)
        {
            GD.PushError($"[geodetic] page update failed during shutdown: {error.Message}");
        }
        finally
        {
            _stop.Dispose();
            _wideTexture?.Dispose();
            _nearTexture?.Dispose();
            _detailTexture?.Dispose();
        }
    }
}
