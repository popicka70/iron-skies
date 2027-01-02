using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.World;
using FileAccess = Godot.FileAccess;
using Key = IronSkies.Game.World.GeodeticTerrain.Key;

namespace IronSkies.Game.World;

/// <summary>
/// Projection-free <see cref="ITerrainSource"/> backed directly by <see cref="GeodeticTerrain.HeightAtLatLon"/>
/// through the active <see cref="GlobeRender.Anchor"/> (zero UTM calls, Spec 0191).
/// </summary>
internal sealed class UniversalGlobeTerrainSource : ITerrainSource
{
    private readonly GeodeticTerrain _terrain;
    private readonly Func<GlobeTangentAnchor> _anchorProvider;
    private readonly int _density;

    internal UniversalGlobeTerrainSource(
        TerrainMeta meta,
        GeodeticTerrain terrain,
        Func<GlobeTangentAnchor> anchorProvider,
        int density = GeodeticTerrain.Fine)
    {
        Meta = meta;
        _terrain = terrain;
        _anchorProvider = anchorProvider;
        _density = density;
    }

    public TerrainMeta Meta { get; }
    internal GeodeticTerrain UnderlyingTerrain => _terrain;
    public double HalfExtent => GlobeTangentAnchor.WindowHalfExtentMeters;
    public int Width => 1024;
    public int Height => 1024;
    public double Spacing => 90.0;
    public IReadOnlyList<TerrainLayer> Layers => Array.Empty<TerrainLayer>();

    public double HeightAt(double east, double north)
    {
        GlobeTangentAnchor anchor = _anchorProvider();
        if (!anchor.TryUnproject(east, north, out _, out double latRad, out double lonRad))
        {
            return GeodeticTerrain.FallbackHeightMeters;
        }

        return _terrain.HeightAtLatLon(
            latRad * GlobeTangentAnchor.RadToDeg,
            lonRad * GlobeTangentAnchor.RadToDeg,
            _density);
    }
}

/// <summary>
/// Projection-free <see cref="IGroundSurface"/> delegating directly to <see cref="GeodeticTerrain.HeightAtLatLon"/>
/// through the active <see cref="GlobeRender.Anchor"/> (zero UTM calls, Spec 0191).
/// </summary>
internal sealed class UniversalGlobeGroundSurface : IGroundSurface
{
    private readonly GeodeticTerrain _terrain;
    private readonly Func<GlobeTangentAnchor> _anchorProvider;

    internal UniversalGlobeGroundSurface(
        GeodeticTerrain terrain,
        Func<GlobeTangentAnchor> anchorProvider)
    {
        _terrain = terrain;
        _anchorProvider = anchorProvider;
    }

    public double HeightAt(double east, double north)
    {
        GlobeTangentAnchor anchor = _anchorProvider();
        if (!anchor.TryUnproject(east, north, out _, out double latRad, out double lonRad))
        {
            return GeodeticTerrain.FallbackHeightMeters;
        }

        return _terrain.HeightAtLatLon(
            latRad * GlobeTangentAnchor.RadToDeg,
            lonRad * GlobeTangentAnchor.RadToDeg,
            GeodeticTerrain.Fine);
    }
}

public sealed partial class TerrainWorld : Node3D
{
    private static readonly StringName ParamGlobalLatitudeSea = new("global_latitude_sea");
    private static readonly StringName ParamSeaUseUv2Lat = new("sea_use_uv2_lat");
    private static readonly StringName ParamTropicalSeaLat = new("tropical_sea_lat");

    private UniversalGlobeImagery? _universalImagery;
    private readonly List<Chunk> _retainedAnchorChunks = new();
    private double _lastSeaTropicalLat = double.NaN;

    internal bool IsUniversalGlobe => Globe?.Mode == GlobeCoordinateMode.UniversalTangent;

    private double UniversalHeightAt(double x, double y, int density)
    {
        if (Globe is not { Mode: GlobeCoordinateMode.UniversalTangent } globe
            || GeographicTerrain is null
            || !globe.Anchor.TryUnproject(x, y, out _, out double latRad, out double lonRad))
        {
            return -10.0;
        }

        double h = GeographicTerrain.HeightAtLatLon(
            latRad * GlobeTangentAnchor.RadToDeg,
            lonRad * GlobeTangentAnchor.RadToDeg,
            density);
        return GeodeticBoundaryFeather.SinkOceanSurfaceForMesh(h);
    }

    private double UniversalFarRingHeightAt(double x, double y, int ringIndex)
    {
        int density = ringIndex <= 1 ? GeodeticTerrain.Fine
            : ringIndex <= 3 ? GeodeticTerrain.Mid
            : GeodeticTerrain.Coarse;
        return UniversalHeightAt(x, y, density);
    }

    private void ApplyUniversalSeaParameters(bool force = false)
    {
        if (_seaMaterial is null || Globe is not { Mode: GlobeCoordinateMode.UniversalTangent } globe)
        {
            return;
        }

        double latDeg = globe.AnchorLatitudeDeg;
        if (globe.Anchor.TryUnproject(_focus.X, -_focus.Z, out _, out double focusLatRad, out _))
        {
            latDeg = focusLatRad * GlobeTangentAnchor.RadToDeg;
        }

        if (force)
        {
            _seaMaterial.SetShaderParameter(ParamGlobalLatitudeSea, 1.0f);
            _seaMaterial.SetShaderParameter(ParamSeaUseUv2Lat, true);
        }

        if (force || double.IsNaN(_lastSeaTropicalLat) || Math.Abs(latDeg - _lastSeaTropicalLat) >= 0.05)
        {
            _lastSeaTropicalLat = latDeg;
            _seaMaterial.SetShaderParameter(ParamTropicalSeaLat, (float)latDeg);
        }
    }

    /// <summary>
    /// Begins a zero-pop 320 km super-anchor recenter: keeps all existing ECEF-anchored near
    /// chunks and far rings visibly locked in world space while clearing the chunk/ring queues
    /// so fresh geometry builds around the new <see cref="GlobeRender.Anchor"/>.
    /// </summary>
    internal void BeginUniversalAnchorRebase()
    {
        if (!IsUniversalGlobe)
        {
            return;
        }

        Interlocked.Increment(ref _chunkGeneration);
        _inFlightChunks.Clear();
        _pendingChunks.Clear();
        _nextPendingChunk = 0;
        _pendingRemovals.Clear();
        _pendingRemovalsSet.Clear();
        while (_chunkResults.TryDequeue(out BuiltChunkResult? stale))
        {
            ReturnChunkBuffers(stale.Data);
        }

        foreach (Chunk chunk in _chunks.Values)
        {
            _retainedAnchorChunks.Add(chunk);
        }

        _chunks.Clear();
        _desired.Clear();
        _lastNearCenterEast = double.NaN;
        _lastNearCenterNorth = double.NaN;
        _lastSeaTropicalLat = double.NaN;
        _farTerrain?.BeginUniversalAnchorRebase();
        _universalImagery?.InvalidateRects();
        ApplyUniversalSeaParameters(force: true);
    }

    internal int RetainedAnchorChunkCount => _retainedAnchorChunks.Count;

    private void RetireUniversalAnchorChunksIfReady()
    {
        if (_retainedAnchorChunks.Count == 0 || PendingChunkCount > 0 || _chunks.Count == 0)
        {
            return;
        }

        for (int i = 0; i < _retainedAnchorChunks.Count; i++)
        {
            Chunk old = _retainedAnchorChunks[i];
            old.Node.Visible = false;
            old.Node.Mesh = null;
            _chunkNodePool.Push(old.Node);
        }

        _retainedAnchorChunks.Clear();
    }

    private void DisposeUniversalGlobeResources()
    {
        _universalImagery?.Dispose();
        _universalImagery = null;
        for (int i = 0; i < _retainedAnchorChunks.Count; i++)
        {
            Chunk old = _retainedAnchorChunks[i];
            if (GodotObject.IsInstanceValid(old.Node))
            {
                old.Node.GetParent()?.RemoveChild(old.Node);
                old.Node.QueueFree();
            }
        }

        _retainedAnchorChunks.Clear();
    }

    /// <summary>
    /// Projection-free geodetic imagery streamer for <see cref="GlobeCoordinateMode.UniversalTangent"/>.
    /// Addresses sparse multi-pack PNG pages (<c>rgb225</c>, <c>rgb900</c>) and 0.5° detail ortho
    /// pages (<c>rgb3600</c>) directly by wrapped geographic indices and unwraps shader rects
    /// relative to <see cref="GlobeRender.AnchorLongitudeDeg"/> without calling UTM projection.
    /// </summary>
    private sealed class UniversalGlobeImagery(
        GeodeticTerrain terrain,
        GlobeRender globe,
        ShaderMaterial material,
        ShaderMaterial? lowlandMaterial) : IDisposable
    {
        private sealed record Layer(Texture2D Texture, int WestInt, int NorthInt, int WidthDeg, int HeightDeg, int PageCount, long Bytes);
        private sealed record DetailLayer(GeodeticDetailGrid.Corner Corner, Texture2D? Texture, int Mask, int PageCount, long Bytes);

        private readonly CancellationTokenSource _stop = new();
        private Key? _focus;
        private Key? _applied;
        private Key? _requested;
        private GeodeticDetailGrid.Corner? _detailFocus;
        private GeodeticDetailGrid.Corner? _detailApplied;
        private GeodeticDetailGrid.Corner? _detailRequested;
        private Task<(Key Center, Layer? Wide, Layer? Near, DetailLayer? Detail)?>? _pending;
        private Task<DetailLayer?>? _detailPending;
        private Texture2D? _wideTexture;
        private Texture2D? _nearTexture;
        private Texture2D? _detailTexture;
        private Layer? _wideLayer;
        private Layer? _nearLayer;
        private GeodeticDetailGrid.Corner? _detailCorner;
        private int _widePages;
        private int _nearPages;
        private int _detailPages;
        private long _wideBytes;
        private long _nearBytes;
        private long _detailBytes;

        internal bool HasPending => _pending is not null || _detailPending is not null;

        internal string Residency => FormattableString.Invariant(
            $"ortho pages near/wide/detail={_nearPages}/{_widePages}/{_detailPages} mipMiB={(_wideBytes + _nearBytes + _detailBytes) / 1048576d:F2}");

        internal void SetFocus(double x, double y, bool immediate)
        {
            if (!globe.Anchor.TryUnproject(x, y, out _, out double latRad, out double lonRad))
            {
                return;
            }

            double latDeg = latRad * GlobeTangentAnchor.RadToDeg;
            double lonDeg = GlobeTangentAnchor.WrapLonDeg(lonRad * GlobeTangentAnchor.RadToDeg);
            var key = new Key(
                GeodeticTerrain.WrapLonDeg((int)Math.Floor(lonDeg)),
                Math.Clamp((int)Math.Floor(latDeg), -90, 89));
            GeodeticDetailGrid.Corner detailCorner = GeodeticDetailGrid.NearestCorner(lonDeg, latDeg);
            _focus = key;
            _detailFocus = detailCorner;
            if (!immediate)
            {
                return;
            }

            if (key != _applied)
            {
                var loaded = Load(key, detailCorner);
                if (loaded is { } atlas)
                {
                    Apply(atlas.Center, atlas.Wide, atlas.Near, atlas.Detail);
                }
            }
            else if (detailCorner != _detailApplied)
            {
                DetailLayer? detail = LoadDetail(detailCorner);
                if (detail is not null)
                {
                    ApplyDetail(detail, log: true);
                }
            }
        }

        internal void InvalidateRects()
        {
            double anchorLon = globe.AnchorLongitudeDeg;
            if (_wideLayer is { } wide)
            {
                SetShaderParam("geo_wide_rect", ComputeRect(wide, anchorLon));
            }
            if (_nearLayer is { } near)
            {
                SetShaderParam("geo_near_rect", ComputeRect(near, anchorLon));
            }
            if (_detailCorner is { } detailCorner && _detailTexture is not null)
            {
                SetShaderParam("geo_detail_rect", ComputeDetailRect(detailCorner, anchorLon));
            }
        }

        internal void Update()
        {
            if (_pending?.IsCompleted == true)
            {
                var done = _pending;
                _pending = null;
                try
                {
                    var result = done.GetAwaiter().GetResult();
                    if (result is { } atlas && (atlas.Center == _focus || _applied is null))
                    {
                        Apply(atlas.Center, atlas.Wide, atlas.Near, atlas.Detail);
                    }
                    else
                    {
                        result?.Wide?.Texture.Dispose();
                        result?.Near?.Texture.Dispose();
                        result?.Detail?.Texture?.Dispose();
                    }
                }
                catch (Exception error)
                {
                    GD.PushWarning($"[universal-globe] imagery update failed: {error.Message}");
                }
            }

            if (_detailPending?.IsCompleted == true)
            {
                var doneDetail = _detailPending;
                _detailPending = null;
                try
                {
                    DetailLayer? detail = doneDetail.GetAwaiter().GetResult();
                    if (detail is not null)
                    {
                        if (detail.Corner == _detailFocus || _detailApplied is null)
                        {
                            ApplyDetail(detail, log: true);
                        }
                        else
                        {
                            detail.Texture?.Dispose();
                        }
                    }
                }
                catch (Exception error)
                {
                    GD.PushWarning($"[universal-globe] detail imagery update failed: {error.Message}");
                }
            }

            if (_pending is null && _focus is { } focus && focus != _applied && focus != _requested)
            {
                _requested = focus;
                GeodeticDetailGrid.Corner? detail = _detailFocus;
                _detailRequested = detail;
                _pending = StartLoad(focus, detail);
            }
            else if (_pending is null && _detailPending is null
                && _detailFocus is { } detailCorner
                && detailCorner != _detailApplied && detailCorner != _detailRequested)
            {
                _detailRequested = detailCorner;
                _detailPending = StartDetailLoad(detailCorner);
            }
        }

        private Task<(Key Center, Layer? Wide, Layer? Near, DetailLayer? Detail)?> StartLoad(
            Key center, GeodeticDetailGrid.Corner? detailCorner) =>
            Task.Run(() => Load(center, detailCorner));

        private Task<DetailLayer?> StartDetailLoad(GeodeticDetailGrid.Corner corner) =>
            Task.Run(() => LoadDetail(corner));

        private (Key Center, Layer? Wide, Layer? Near, DetailLayer? Detail)? Load(
            Key center, GeodeticDetailGrid.Corner? detailCorner)
        {
            if (_stop.IsCancellationRequested)
            {
                return null;
            }

            Layer? wide = LoadLayer(center, pixels: 225, halfX: 8, halfY: 4);
            Layer? near = LoadLayer(center, pixels: 900, halfX: 1, halfY: 1);
            DetailLayer? detail = detailCorner is { } corner ? LoadDetail(corner) : null;
            return (center, wide, near, detail);
        }

        private DetailLayer? LoadDetail(GeodeticDetailGrid.Corner corner)
        {
            if (_stop.IsCancellationRequested)
            {
                return null;
            }

            int side = GeodeticDetailGrid.WindowSide;
            var pages = new Image?[side * side];
            Image? atlas = null;
            try
            {
                Parallel.For(0, side * side, idx =>
                {
                    if (_stop.IsCancellationRequested)
                    {
                        return;
                    }

                    int col = idx % side;
                    int row = idx / side;
                    GeodeticDetailGrid.Cell cell = GeodeticDetailGrid.WindowCell(corner, col, row);
                    string? path = terrain.ResolveDetailPath(cell);
                    if (path is null)
                    {
                        return;
                    }

                    byte[] bytes = ReadFileBytes(path);
                    if (bytes.Length == 0)
                    {
                        return;
                    }

                    var page = new Image();
                    if (page.LoadJpgFromBuffer(bytes) != Error.Ok
                        || page.GetWidth() != GeodeticDetailGrid.PagePixels
                        || page.GetHeight() != GeodeticDetailGrid.PagePixels)
                    {
                        page.Dispose();
                        GD.PushWarning($"[universal-globe] ignoring invalid detail ortho page: {path}");
                        return;
                    }

                    if (page.GetFormat() != Image.Format.Rgba8)
                    {
                        page.Convert(Image.Format.Rgba8);
                    }

                    pages[idx] = page;
                });

                if (_stop.IsCancellationRequested)
                {
                    return null;
                }

                int mask = 0;
                int count = 0;
                var srcRect = new Rect2I(0, 0, GeodeticDetailGrid.PagePixels, GeodeticDetailGrid.PagePixels);
                for (int row = 0; row < side; row++)
                {
                    for (int col = 0; col < side; col++)
                    {
                        if (pages[row * side + col] is not { } page)
                        {
                            continue;
                        }

                        atlas ??= Image.CreateEmpty(
                            GeodeticDetailGrid.AtlasPixels, GeodeticDetailGrid.AtlasPixels,
                            false, Image.Format.Rgba8);
                        atlas.BlitRect(page, srcRect, new Vector2I(
                            col * GeodeticDetailGrid.PagePixels, row * GeodeticDetailGrid.PagePixels));
                        mask |= GeodeticDetailGrid.CellBit(col, row);
                        count++;
                    }
                }

                if (atlas is null || mask == 0)
                {
                    return new DetailLayer(corner, null, 0, 0, 0L);
                }

                long bytesEst = (long)atlas.GetWidth() * atlas.GetHeight() * 16 / 3;
                Texture2D texture = SlicedTexture.Create(atlas, _stop.Token);
                return new DetailLayer(corner, texture, mask, count, bytesEst);
            }
            finally
            {
                foreach (Image? page in pages)
                {
                    page?.Dispose();
                }

                atlas?.Dispose();
            }
        }

        private Layer? LoadLayer(Key center, int pixels, int halfX, int halfY)
        {
            int west = center.West - halfX;
            int north = center.South + halfY + 1;
            int width = 2 * halfX + 1;
            int height = 2 * halfY + 1;
            int total = width * height;
            var pages = new Image?[total];
            Image? atlas = null;
            try
            {
                Parallel.For(0, total, idx =>
                {
                    if (_stop.IsCancellationRequested)
                    {
                        return;
                    }

                    int i = idx % width;
                    int j = idx / width;
                    int south = north - j - 1;
                    if (south < -90 || south >= 90)
                    {
                        return;
                    }

                    var key = new Key(GeodeticTerrain.WrapLonDeg(west + i), south);
                    if (!terrain.HasPage(key))
                    {
                        return;
                    }

                    string? dir = terrain.ResolveDirectoryForPage(key);
                    if (dir is null)
                    {
                        return;
                    }

                    string path = $"{dir}/rgb{pixels}/{key.West}_{key.South}.bin";
                    byte[] bytes = ReadFileBytes(path);
                    if (bytes.Length == 0)
                    {
                        return;
                    }

                    var page = new Image();
                    if (page.LoadPngFromBuffer(bytes) != Error.Ok
                        || page.GetWidth() != pixels
                        || page.GetHeight() != pixels)
                    {
                        page.Dispose();
                        return;
                    }

                    if (page.GetFormat() != Image.Format.Rgba8)
                    {
                        page.Convert(Image.Format.Rgba8);
                    }

                    pages[idx] = page;
                });

                if (_stop.IsCancellationRequested)
                {
                    return null;
                }

                int count = 0;
                var srcRect = new Rect2I(0, 0, pixels, pixels);
                for (int j = 0; j < height; j++)
                {
                    for (int i = 0; i < width; i++)
                    {
                        if (pages[j * width + i] is not { } page)
                        {
                            continue;
                        }

                        atlas ??= Image.CreateEmpty(width * pixels, height * pixels, false, Image.Format.Rgba8);
                        atlas.BlitRect(page, srcRect, new Vector2I(i * pixels, j * pixels));
                        count++;
                    }
                }

                if (atlas is null || count == 0)
                {
                    return null;
                }

                long bytesEst = (long)atlas.GetWidth() * atlas.GetHeight() * 16 / 3;
                Texture2D texture = SlicedTexture.Create(atlas, _stop.Token);
                return new Layer(texture, west, north, width, height, count, bytesEst);
            }
            finally
            {
                foreach (Image? page in pages)
                {
                    page?.Dispose();
                }

                atlas?.Dispose();
            }
        }

        private static byte[] ReadFileBytes(string path)
        {
            string global = ProjectSettings.GlobalizePath(path);
            if (!string.IsNullOrEmpty(global)
                && !global.StartsWith("res://", StringComparison.Ordinal)
                && !global.StartsWith("user://", StringComparison.Ordinal)
                && System.IO.File.Exists(global))
            {
                return System.IO.File.ReadAllBytes(global);
            }

            return FileAccess.FileExists(path) ? FileAccess.GetFileAsBytes(path) : Array.Empty<byte>();
        }

        private static Vector4 ComputeRect(Layer layer, double anchorLonDeg)
        {
            double centerLon = layer.WestInt + layer.WidthDeg * 0.5;
            double turns = Math.Round((anchorLonDeg - centerLon) / 360.0);
            float unwrappedWest = (float)(layer.WestInt + turns * 360.0);
            return new Vector4(unwrappedWest, -layer.NorthInt, layer.WidthDeg, layer.HeightDeg);
        }

        private static Vector4 ComputeDetailRect(GeodeticDetailGrid.Corner corner, double anchorLonDeg)
        {
            (float west, float negNorth, float width, float height) =
                GeodeticDetailGrid.WindowShaderRect(corner, anchorLonDeg);
            return new Vector4(west, negNorth, width, height);
        }

        private void Apply(Key center, Layer? wide, Layer? near, DetailLayer? detail)
        {
            double anchorLon = globe.AnchorLongitudeDeg;
            _applied = center;
            if (wide is not null)
            {
                Texture2D? old = _wideTexture;
                _wideTexture = wide.Texture;
                _wideLayer = wide;
                _widePages = wide.PageCount;
                _wideBytes = wide.Bytes;
                SetShaderParam("geo_wide_tex", _wideTexture);
                SetShaderParam("geo_wide_rect", ComputeRect(wide, anchorLon));
                old?.Dispose();
            }
            else
            {
                Texture2D? old = _wideTexture;
                _wideTexture = null;
                _wideLayer = null;
                _widePages = 0;
                _wideBytes = 0;
                SetShaderParam("geo_wide_tex", default);
                old?.Dispose();
            }

            if (near is not null)
            {
                Texture2D? old = _nearTexture;
                _nearTexture = near.Texture;
                _nearLayer = near;
                _nearPages = near.PageCount;
                _nearBytes = near.Bytes;
                SetShaderParam("geo_near_tex", _nearTexture);
                SetShaderParam("geo_near_rect", ComputeRect(near, anchorLon));
                old?.Dispose();
            }
            else
            {
                Texture2D? old = _nearTexture;
                _nearTexture = null;
                _nearLayer = null;
                _nearPages = 0;
                _nearBytes = 0;
                SetShaderParam("geo_near_tex", default);
                old?.Dispose();
            }

            if (detail is not null)
            {
                ApplyDetail(detail, log: false);
            }

            GD.Print($"[geodetic] {center.West},{center.South} {Residency}; {terrain.Residency}");
        }

        private void ApplyDetail(DetailLayer detail, bool log)
        {
            _detailApplied = detail.Corner;
            _detailPages = detail.PageCount;
            if (detail.Texture is null || detail.Mask == 0)
            {
                Texture2D? oldDetail = _detailTexture;
                _detailTexture = null;
                _detailCorner = null;
                _detailBytes = 0;
                SetShaderParam("geo_detail_tex", default);
                SetShaderParam("geo_detail_enabled", false);
                SetShaderParam("geo_detail_mask", 0);
                oldDetail?.Dispose();
                if (log)
                {
                    GD.Print($"[geodetic] detail off at {detail.Corner.EastHalfDeg * 0.5:0.0},{detail.Corner.NorthHalfDeg * 0.5:0.0}");
                }

                return;
            }

            Texture2D? old = _detailTexture;
            _detailTexture = detail.Texture;
            _detailCorner = detail.Corner;
            _detailBytes = detail.Bytes;
            SetShaderParam("geo_detail_tex", _detailTexture);
            SetShaderParam("geo_detail_rect", ComputeDetailRect(detail.Corner, globe.AnchorLongitudeDeg));
            SetShaderParam("geo_detail_mask", detail.Mask);
            SetShaderParam("geo_detail_enabled", true);
            old?.Dispose();
            if (log)
            {
                GD.Print($"[geodetic] detail {detail.Corner.EastHalfDeg * 0.5:0.0},{detail.Corner.NorthHalfDeg * 0.5:0.0} {Residency}");
            }
        }

        private void SetShaderParam(StringName name, Variant value)
        {
            using (value)
            {
                if (GodotObject.IsInstanceValid(material))
                {
                    material.SetShaderParameter(name, value);
                }

                if (lowlandMaterial is not null && GodotObject.IsInstanceValid(lowlandMaterial))
                {
                    lowlandMaterial.SetShaderParameter(name, value);
                }
            }
        }

        public void Dispose()
        {
            _stop.Cancel();
            try
            {
                var leftover = _pending?.GetAwaiter().GetResult();
                leftover?.Wide?.Texture.Dispose();
                leftover?.Near?.Texture.Dispose();
                leftover?.Detail?.Texture?.Dispose();
                var leftoverDetail = _detailPending?.GetAwaiter().GetResult();
                leftoverDetail?.Texture?.Dispose();
            }
            catch
            {
                // Ignore cancellation/IO errors during teardown.
            }
            finally
            {
                _stop.Dispose();
                SetShaderParam("geo_wide_tex", default);
                SetShaderParam("geo_near_tex", default);
                SetShaderParam("geo_detail_tex", default);
                SetShaderParam("geo_detail_enabled", false);
                SetShaderParam("geo_detail_mask", 0);
                _wideTexture?.Dispose();
                _nearTexture?.Dispose();
                _detailTexture?.Dispose();
                _wideTexture = null;
                _nearTexture = null;
                _detailTexture = null;
                _wideLayer = null;
                _nearLayer = null;
                _detailCorner = null;
            }
        }
    }
}
