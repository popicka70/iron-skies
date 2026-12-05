using System;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using static IronSkies.Game.World.GeodeticTerrain;
using FileAccess = Godot.FileAccess;
using Key = IronSkies.Game.World.GeodeticTerrain.Key;

namespace IronSkies.Game.World;

internal sealed class GeodeticImagery(GeodeticTerrain terrain, ShaderMaterial material) : IDisposable
{
    private sealed record Layer(Image Image, Vector4 Rect, int PageCount) : IDisposable
    {
        public void Dispose() => Image.Dispose();
    }

    private sealed record Atlas(Key Center, Layer Wide, Layer Near) : IDisposable
    {
        public void Dispose()
        {
            Wide.Dispose();
            Near.Dispose();
        }
    }

    private readonly CancellationTokenSource _stop = new();
    private Key? _focus, _applied;
    private Key? _requested;
    private Task<Atlas?>? _pending;
    private ImageTexture? _wideTexture, _nearTexture;
    private int _widePages, _nearPages;
    private long _textureBytes;

    internal string Residency => FormattableString.Invariant(
        $"ortho pages near/wide={_nearPages}/{_widePages} mipMiB={_textureBytes / 1048576d:F2}");

    internal void SetFocus(double east, double north, bool immediate)
    {
        _focus = PageAt(terrain.AtGrid(east, north));
        if (immediate && _focus != _applied)
        {
            using var atlas = Load(_focus.Value, prefetch: false);
            if (atlas is not null)
                Apply(atlas);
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
        if (_pending is null && _focus is { } focus && focus != _applied && focus != _requested)
        {
            _requested = focus;
            _pending = Task.Run(() => Load(focus, prefetch: true));
        }
    }

    private Atlas? Load(Key center, bool prefetch)
    {
        if (prefetch)
            terrain.Prefetch(center, _stop.Token);
        Layer? wide = LoadLayer(center, 225, 8, 4);
        if (wide is null)
            return null;
        try
        {
            Layer? near = LoadLayer(center, 900, 1, 1);
            if (near is null)
                return null;
            var result = new Atlas(center, wide, near);
            wide = null;
            return result;
        }
        finally
        {
            wide?.Dispose();
        }
    }

    private Layer? LoadLayer(Key center, int pixels, int halfX, int halfY)
    {
        int west = center.West - halfX, north = center.South + halfY + 1;
        int width = 2 * halfX + 1, height = 2 * halfY + 1;
        Image? atlas = Image.CreateEmpty(width * pixels, height * pixels, false, Image.Format.Rgba8);
        try
        {
            int count = 0;
            var rect = new Rect2I(0, 0, pixels, pixels);
            for (int j = 0; j < height; j++)
            for (int i = 0; i < width; i++)
            {
                if (_stop.IsCancellationRequested)
                    return null;
                var key = new Key(west + i, north - j - 1);
                if (!terrain.Extent.Contains(key))
                    continue;
                string path = $"{terrain.Directory}/rgb{pixels}/{key.West}_{key.South}.bin";
                byte[] bytes = FileAccess.GetFileAsBytes(path);
                using var page = new Image();
                if (bytes.Length == 0 || page.LoadPngFromBuffer(bytes) != Error.Ok ||
                    page.GetWidth() != pixels || page.GetHeight() != pixels)
                    throw new System.IO.InvalidDataException($"Missing or invalid geodetic imagery page: {path}");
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
            atlas?.Dispose();
        }
    }

    private void Apply(Atlas atlas)
    {
        _wideTexture = Upload(_wideTexture, atlas.Wide.Image);
        _nearTexture = Upload(_nearTexture, atlas.Near.Image);
        _applied = atlas.Center;
        _widePages = atlas.Wide.PageCount;
        _nearPages = atlas.Near.PageCount;
        _textureBytes = atlas.Wide.Image.GetDataSize() + atlas.Near.Image.GetDataSize();
        material.SetShaderParameter("geo_wide_tex", _wideTexture);
        material.SetShaderParameter("geo_near_tex", _nearTexture);
        material.SetShaderParameter("geo_wide_rect", atlas.Wide.Rect);
        material.SetShaderParameter("geo_near_rect", atlas.Near.Rect);
        GD.Print($"[geodetic] {atlas.Center.West},{atlas.Center.South} {Residency}; {terrain.Residency}");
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
        }
    }
}
