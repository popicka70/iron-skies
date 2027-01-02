using System;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using static IronSkies.Game.World.GeodeticTerrain;
using FileAccess = Godot.FileAccess;
using Key = IronSkies.Game.World.GeodeticTerrain.Key;

namespace IronSkies.Game.World;

internal sealed class GeodeticImagery(GeodeticTerrain terrain, ShaderMaterial material, ShaderMaterial? lowlandMaterial = null) : IDisposable
{
    /// <summary>
    /// A finished atlas texture. It is created on the loader thread, because the upload of a
    /// 30-70 MB atlas from the main thread is one long frame. The owner takes it with <see cref="Take"/>.
    /// </summary>
    private sealed class AtlasTexture : IDisposable
    {
        private Texture2D? _texture;

        public AtlasTexture(Image image, CancellationToken stop)
        {
            Bytes = (long)image.GetWidth() * image.GetHeight() * 16 / 3; // RGBA with mipmaps
            _texture = SlicedTexture.Create(image, stop);
        }

        public long Bytes { get; }

        public Texture2D Take()
        {
            Texture2D texture = _texture ?? throw new InvalidOperationException("atlas texture already taken");
            _texture = null;
            return texture;
        }

        public void Dispose()
        {
            _texture?.Dispose();
            _texture = null;
        }
    }

    private sealed record Layer(AtlasTexture Texture, Vector4 Rect, int PageCount) : IDisposable
    {
        public void Dispose() => Texture.Dispose();
    }

    private sealed record StagedLayer(Key Center, Layer Layer) : IDisposable
    {
        public void Dispose() => Layer.Dispose();
    }

    private sealed record DetailAtlas(
        GeodeticDetailGrid.Corner Corner, AtlasTexture? Texture, Vector4 Rect, int Mask, int PageCount) : IDisposable
    {
        public void Dispose() => Texture?.Dispose();
    }

    private sealed class Atlas(Key center, Layer wide, Layer near, DetailAtlas? detail) : IDisposable
    {
        public Key Center { get; } = center;
        public Layer? Wide { get; private set; } = wide;
        public Layer? Near { get; private set; } = near;
        public DetailAtlas? Detail { get; private set; } = detail;

        public (Layer? Wide, Layer? Near, DetailAtlas? Detail) Detach()
        {
            Layer? wide = Wide;
            Layer? near = Near;
            DetailAtlas? detail = Detail;
            Wide = null;
            Near = null;
            Detail = null;
            return (wide, near, detail);
        }

        public void Dispose()
        {
            Wide?.Dispose();
            Near?.Dispose();
            Detail?.Dispose();
        }
    }

    private readonly CancellationTokenSource _stop = new();
    private readonly string? _detailDirectory = ResolveDetailDirectory(terrain.Directory);
    private Key? _focus, _applied;
    private double _focusLonDeg;
    private Key? _requested;
    private GeodeticDetailGrid.Corner? _detailFocus, _detailApplied, _detailRequested;
    private Task<Atlas?>? _pending;
    private Task<DetailAtlas?>? _detailPending;
    private StagedLayer? _pendingWide, _pendingNear;
    private DetailAtlas? _pendingDetail;
    private int _uploadDeferFrames;
    private Texture2D? _wideTexture, _nearTexture, _detailTexture;
    private int _widePages, _nearPages, _detailPages;
    private long _wideTextureBytes, _nearTextureBytes, _detailTextureBytes;

    internal bool HasPending => _pending is not null || _detailPending is not null || HasStagedUploads;

    private bool HasStagedUploads =>
        _pendingWide is not null || _pendingNear is not null || _pendingDetail is not null;

    internal string Residency => FormattableString.Invariant(
        $"ortho pages near/wide/detail={_nearPages}/{_widePages}/{_detailPages} mipMiB={(_wideTextureBytes + _nearTextureBytes + _detailTextureBytes) / 1048576d:F2}");

    private static string? ResolveDetailDirectory(string terrainDirectory)
    {
        bool isSolomons = terrainDirectory.Contains("solomons", StringComparison.OrdinalIgnoreCase);
        string[] candidates = isSolomons
            ? new[]
            {
                "user://terrain/solomons-geodetic-detail-1942/rgb3600",
                "res://assets/terrain/solomons-geodetic-detail-1942/rgb3600",
                $"{terrainDirectory}/rgb3600",
            }
            : new[]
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
        double lonDeg = p.Longitude / GlobeGeodesy.Degrees;
        double latDeg = p.Latitude / GlobeGeodesy.Degrees;
        _focusLonDeg = lonDeg;
        _focus = PageAt(p);
        _detailFocus = _detailDirectory is null && terrain.MountedPacks.Count == 0
            ? null
            : GeodeticDetailGrid.NearestCorner(lonDeg, latDeg);
        if (immediate && (_focus != _applied || _detailFocus != _detailApplied))
        {
            ClearStagedUploads();
            if (_focus != _applied)
            {
                using var atlas = Load(_focus.Value, _focusLonDeg, _detailFocus, prefetch: false);
                if (atlas is not null)
                    Apply(atlas);
            }
            else if (_detailFocus is { } detailCorner)
            {
                using var detail = LoadDetail(detailCorner, _focusLonDeg);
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
                    StageAtlas(atlas);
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
                DetailAtlas? detail = completed.GetAwaiter().GetResult();
                if (detail is not null)
                {
                    if (detail.Corner == _detailFocus || _detailApplied is null)
                    {
                        _pendingDetail?.Dispose();
                        _pendingDetail = detail;
                    }
                    else
                    {
                        detail.Dispose();
                    }
                }
            }
            catch (Exception error) when (error is System.IO.IOException or System.IO.InvalidDataException)
            {
                GD.PushError($"[geodetic] detail update failed at {_detailRequested}: {error.Message}");
            }
        }

        DrainOneStagedUpload();

        if (!HasStagedUploads)
        {
            if (_pending is null && _focus is { } focus && focus != _applied && focus != _requested)
            {
                _requested = focus;
                GeodeticDetailGrid.Corner? detail = _detailFocus;
                _detailRequested = detail;
                _pending = StartLoad(focus, _focusLonDeg, detail);
            }
            else if (_pending is null && _detailPending is null
                     && _detailFocus is { } detailCorner
                     && detailCorner != _detailApplied && detailCorner != _detailRequested)
            {
                _detailRequested = detailCorner;
                _detailPending = StartDetailLoad(detailCorner, _focusLonDeg);
            }
        }
    }

    // Keep the closures out of Update, which runs every frame.
    private Task<Atlas?> StartLoad(Key center, double focusLonDeg, GeodeticDetailGrid.Corner? detailCorner) =>
        Task.Run(() => Load(center, focusLonDeg, detailCorner, prefetch: true));

    private Task<DetailAtlas?> StartDetailLoad(GeodeticDetailGrid.Corner corner, double focusLonDeg) =>
        Task.Run(() => LoadDetail(corner, focusLonDeg));

    private Atlas? Load(Key center, double focusLonDeg, GeodeticDetailGrid.Corner? detailCorner, bool prefetch)
    {
        if (prefetch)
            terrain.Prefetch(center, _stop.Token);
        Layer? wide = LoadLayer(center, focusLonDeg, 225, 8, 4);
        if (wide is null)
            return null;
        Layer? near = null;
        DetailAtlas? detail = null;
        try
        {
            near = LoadLayer(center, focusLonDeg, 900, 1, 1);
            if (near is null)
                return null;
            if (detailCorner is { } corner)
                detail = LoadDetail(corner, focusLonDeg);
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

    private DetailAtlas? LoadDetail(GeodeticDetailGrid.Corner corner, double focusLonDeg)
    {
        if (_detailDirectory is null && terrain.MountedPacks.Count == 0)
            return null;
        (float west, float negNorth, float width, float height) =
            GeodeticDetailGrid.WindowShaderRect(corner, focusLonDeg);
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
                string? path = terrain.ResolveDetailPath(cell);
                if (path is null && _detailDirectory is not null)
                {
                    string fallback = $"{_detailDirectory}/{cell.FileName}";
                    if (FileAccess.FileExists(fallback))
                        path = fallback;
                }
                if (path is null)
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
                if (page.GetFormat() != Image.Format.Rgba8)
                    page.Convert(Image.Format.Rgba8);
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
                    false, Image.Format.Rgba8);
                atlas.BlitRect(page, srcRect, new Vector2I(
                    col * GeodeticDetailGrid.PagePixels, row * GeodeticDetailGrid.PagePixels));
                mask |= GeodeticDetailGrid.CellBit(col, row);
                count++;
            }
            if (atlas is null)
                return new DetailAtlas(corner, null, rect, 0, 0);
            return new DetailAtlas(corner, new AtlasTexture(atlas, _stop.Token), rect, mask, count);
        }
        finally
        {
            foreach (Image? page in pages)
                page?.Dispose();
            atlas?.Dispose();
        }
    }

    private static float UnwrapWestForFocus(int westInt, int widthDeg, double focusLonDeg)
    {
        double centerLon = westInt + widthDeg * 0.5;
        double turns = Math.Round((focusLonDeg - centerLon) / 360.0);
        return (float)(westInt + turns * 360.0);
    }

    private Layer? LoadLayer(Key center, double focusLonDeg, int pixels, int halfX, int halfY)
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
                int south = north - j - 1;
                if (south < -90 || south >= 90)
                    return;
                var key = new Key(WrapLonDeg(west + i), south);
                if (!terrain.HasPage(key))
                    return;
                string? dir = terrain.ResolveDirectoryForPage(key);
                if (dir is null)
                    return;
                string path = $"{dir}/rgb{pixels}/{key.West}_{key.South}.bin";
                if (!FileAccess.FileExists(path))
                    return;
                byte[] bytes = ReadFileBytes(path);
                if (bytes.Length == 0)
                    return;
                var page = new Image();
                if (page.LoadPngFromBuffer(bytes) != Error.Ok ||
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
            float unwrappedWest = UnwrapWestForFocus(west, width, focusLonDeg);
            return new Layer(new AtlasTexture(atlas, _stop.Token), new Vector4(unwrappedWest, -north, width, height), count);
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

    private void StageAtlas(Atlas atlas)
    {
        ClearStagedUploads();
        (Layer? wide, Layer? near, DetailAtlas? detail) = atlas.Detach();
        if (wide is not null)
            _pendingWide = new StagedLayer(atlas.Center, wide);
        if (near is not null)
            _pendingNear = new StagedLayer(atlas.Center, near);
        _pendingDetail = detail;
    }

    private void ClearStagedUploads()
    {
        _pendingWide?.Dispose();
        _pendingWide = null;
        _pendingNear?.Dispose();
        _pendingNear = null;
        _pendingDetail?.Dispose();
        _pendingDetail = null;
        _uploadDeferFrames = 0;
    }

    private void DrainOneStagedUpload()
    {
        if (!HasStagedUploads)
        {
            _uploadDeferFrames = 0;
            return;
        }

        if (_pendingWide is null && _pendingNear is null
            && _pendingDetail is { } emptyDetail
            && (emptyDetail.Texture is null || emptyDetail.Mask == 0))
        {
            _pendingDetail = null;
            using (emptyDetail)
                ApplyDetail(emptyDetail, log: true);
            _uploadDeferFrames = 0;
            return;
        }

        if (StreamBudget.IsRebaseSuppressed
            || (StreamBudget.RemainingMilliseconds <= 0.5 && _uploadDeferFrames < 2))
        {
            _uploadDeferFrames++;
            return;
        }

        _uploadDeferFrames = 0;
        long uploadStart = Stopwatch.GetTimestamp();

        if (_pendingWide is { } wide)
        {
            _pendingWide = null;
            using (wide)
                ApplyWide(wide.Layer);
        }
        else if (_pendingNear is { } near)
        {
            _pendingNear = null;
            using (near)
                ApplyNear(near.Center, near.Layer);
            if (_pendingDetail is null)
                GD.Print($"[geodetic] {near.Center.West},{near.Center.South} {Residency}; {terrain.Residency}");
        }
        else if (_pendingDetail is { } detail)
        {
            _pendingDetail = null;
            using (detail)
                ApplyDetail(detail, log: true);
        }

        double uploadMs = (Stopwatch.GetTimestamp() - uploadStart) * 1000.0 / Stopwatch.Frequency;
        StreamBudget.Consume(uploadMs);
        PerfTrace.AddTerrain(uploadMs);
    }

    private void Apply(Atlas atlas)
    {
        if (atlas.Wide is { } wide)
            ApplyWide(wide);
        if (atlas.Near is { } near)
            ApplyNear(atlas.Center, near);
        if (atlas.Detail is { } detail)
            ApplyDetail(detail, log: false);
        GD.Print($"[geodetic] {atlas.Center.West},{atlas.Center.South} {Residency}; {terrain.Residency}");
    }

    private void ApplyWide(Layer wide)
    {
        Texture2D? old = _wideTexture;
        _wideTexture = wide.Texture.Take();
        _widePages = wide.PageCount;
        _wideTextureBytes = wide.Texture.Bytes;
        SetShaderParam("geo_wide_tex", _wideTexture);
        SetShaderParam("geo_wide_rect", wide.Rect);
        old?.Dispose();
    }

    private void ApplyNear(Key center, Layer near)
    {
        Texture2D? old = _nearTexture;
        _nearTexture = near.Texture.Take();
        _applied = center;
        _nearPages = near.PageCount;
        _nearTextureBytes = near.Texture.Bytes;
        SetShaderParam("geo_near_tex", _nearTexture);
        SetShaderParam("geo_near_rect", near.Rect);
        old?.Dispose();
    }

    private void ApplyDetail(DetailAtlas detail, bool log = true)
    {
        _detailApplied = detail.Corner;
        _detailPages = detail.PageCount;
        if (detail.Texture is null || detail.Mask == 0)
        {
            Texture2D? oldDetail = _detailTexture;
            _detailTexture = null;
            _detailTextureBytes = 0;
            SetShaderParam("geo_detail_tex", default);
            SetShaderParam("geo_detail_enabled", false);
            SetShaderParam("geo_detail_mask", 0);
            oldDetail?.Dispose();
            if (log)
                GD.Print($"[geodetic] detail off at {detail.Corner.EastHalfDeg * 0.5:0.0},{detail.Corner.NorthHalfDeg * 0.5:0.0}");
            return;
        }

        Texture2D? old = _detailTexture;
        _detailTexture = detail.Texture.Take();
        _detailTextureBytes = detail.Texture.Bytes;
        SetShaderParam("geo_detail_tex", _detailTexture);
        SetShaderParam("geo_detail_rect", detail.Rect);
        SetShaderParam("geo_detail_mask", detail.Mask);
        SetShaderParam("geo_detail_enabled", true);
        old?.Dispose();
        if (log)
            GD.Print($"[geodetic] detail {detail.Corner.EastHalfDeg * 0.5:0.0},{detail.Corner.NorthHalfDeg * 0.5:0.0} {Residency}");
    }

    private void SetShaderParam(StringName name, Variant value)
    {
        using (value)
        {
            if (GodotObject.IsInstanceValid(material))
                material.SetShaderParameter(name, value);
            if (lowlandMaterial is not null && GodotObject.IsInstanceValid(lowlandMaterial))
                lowlandMaterial.SetShaderParameter(name, value);
        }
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
            ClearStagedUploads();
            _stop.Dispose();
            SetShaderParam("geo_wide_tex", default);
            SetShaderParam("geo_near_tex", default);
            SetShaderParam("geo_detail_tex", default);
            _wideTexture?.Dispose();
            _nearTexture?.Dispose();
            _detailTexture?.Dispose();
            _wideTexture = null;
            _nearTexture = null;
            _detailTexture = null;
        }
    }
}
