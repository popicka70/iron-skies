using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game.Map;

/// <summary>
/// Background asynchronous topographic base-map &amp; regional rail/road corridor baker for
/// <see cref="NavigationChartPanel"/> (ADR-0071 / Spec 0171). Safely unwraps
/// <see cref="CarvedTerrain"/> and <see cref="MountainPatchManager"/> before off-thread DEM
/// sampling (avoiding 64-tile <see cref="WaterwayData"/> LRU stalls), caches optional
/// continental forest canopy &amp; landcover masks lazily on first map open, and uploads
/// finished RGBA8 rasters into a reusable <see cref="ImageTexture"/> with 0 B/frame steady state.
/// </summary>
internal sealed class NavigationChartTerrainBaker : IDisposable
{
    private const int CompactRasterSize = 256;
    private const int LargeRasterSize = 512;
    private const int MaxCorridorSegments = 3_200;

    private readonly object _sync = new();
    private ITerrainSource? _uncarvedTerrain;
    private GeodeticTerrain? _geoTerrain;
    private bool _isUniversalGlobe;
    private WaterMask? _waterMask;
    private StructureStreamer? _structures;
    private string _terrainDirectory = string.Empty;
    private TerrainOrigin _origin = null!;

    // Optional lazily loaded CPU landcover / continental forest canopy rasters.
    private bool _masksLoaded;
    private byte[]? _landcoverRgba;
    private int _landcoverW, _landcoverH;
    private double _landcoverHalfExtent;

    private byte[]? _canopyRgba;
    private int _canopyW, _canopyH;
    private double _canopyHalfExtent;

    private byte[]? _canopyEastRgba;
    private int _canopyEastW, _canopyEastH;
    private double _canopyEastMinE, _canopyEastMaxE, _canopyEastMinN, _canopyEastMaxN;

    // Reusable worker workspaces (one per size so steady-state re-renders allocate 0 B).
    private readonly NavigationChartTerrainRasterizer.Workspace _compactWs = new(CompactRasterSize);
    private readonly NavigationChartTerrainRasterizer.Workspace _largeWs = new(LargeRasterSize);
    private readonly NavSpotHeight[] _publishedSpotHeights = new NavSpotHeight[NavigationChartTerrainRasterizer.MaxSpotHeights];
    private double[] _publishedHeights = Array.Empty<double>();
    private int _publishedHeightSize;

    // Pending baked image staging from worker -> main thread.
    private byte[]? _pendingRgba;
    private int _pendingSize;
    private NavigationChartTerrainRasterizer.RenderRequest _pendingReq;
    private int _pendingSpotCount;
    private readonly NavSpotHeight[] _pendingSpots = new NavSpotHeight[NavigationChartTerrainRasterizer.MaxSpotHeights];
    private double _pendingMinorContourM = 100.0;
    private double _pendingMajorContourM = 500.0;
    private bool _hasPendingUpload;
    private bool _bakeInFlight;
    private bool _disposed;

    // Currently active GPU texture & its exact geographic footprint (for smooth pan/zoom reprojection).
    private Image? _gpuImage;
    private ImageTexture? _gpuTexture;
    private int _gpuSize;
    private bool _hasPublishedTexture;
    private NavigationChartTerrainRasterizer.RenderRequest _publishedReq;
    private NavigationChartTerrainRasterizer.RenderRequest _lastRequestedReq;
    private int _lastRequestedSize;
    private bool _hasRequested;

    // Lazy regional rail/road corridor streaming.
    private RailNetworkGraph? _externalRailGraph;
    private RoadNetworkGraph? _externalRoadGraph;
    private bool _corridorTaskInFlight;
    private bool _hasCorridorCenter;
    private double _corridorCenterE;
    private double _corridorCenterN;
    private NavCorridorSegment[]? _pendingRailSegs;
    private NavCorridorSegment[]? _pendingRoadSegs;
    private bool _hasPendingCorridors;

    public ImageTexture? Texture => _hasPublishedTexture ? _gpuTexture : null;
    public NavigationChartTerrainRasterizer.RenderRequest PublishedRequest => _publishedReq;
    public bool HasTexture => _hasPublishedTexture;
    public double MinorContourIntervalM { get; private set; } = 100.0;
    public double MajorContourIntervalM { get; private set; } = 500.0;
    public int SpotHeightCount { get; private set; }
    public ReadOnlySpan<NavSpotHeight> SpotHeights => _publishedSpotHeights.AsSpan(0, SpotHeightCount);

    public void Configure(
        ITerrainSource? terrainSource,
        WaterMask? waterMask,
        string terrainDirectory,
        TerrainOrigin origin,
        RailNetworkGraph? railGraph = null,
        RoadNetworkGraph? roadGraph = null,
        StructureStreamer? structures = null)
    {
        bool isUniversal = terrainSource is UniversalGlobeTerrainSource
            || (terrainDirectory?.Contains(TheatreCatalog.EarthGlobeId, StringComparison.OrdinalIgnoreCase) ?? false);
        ITerrainSource? uncarved = UnwrapUncarved(terrainSource);
        lock (_sync)
        {
            _uncarvedTerrain = uncarved;
            _geoTerrain = uncarved as GeodeticTerrain;
            _isUniversalGlobe = isUniversal;
            _waterMask = waterMask;
            _structures = structures;
            _terrainDirectory = terrainDirectory ?? string.Empty;
            _origin = origin;
            _externalRailGraph = railGraph;
            _externalRoadGraph = roadGraph;
            _hasRequested = false;
            _hasCorridorCenter = false;
            _masksLoaded = false;
            _landcoverRgba = null;
            _canopyRgba = null;
            _canopyEastRgba = null;
        }
    }

    public void SetStructureStreamer(StructureStreamer? structures)
    {
        lock (_sync)
        {
            if (ReferenceEquals(_structures, structures)) return;
            _structures = structures;
            _hasCorridorCenter = false;
        }
    }

    public void SetExternalGraphs(RailNetworkGraph? railGraph, RoadNetworkGraph? roadGraph)
    {
        lock (_sync)
        {
            bool changed = !ReferenceEquals(_externalRailGraph, railGraph)
                || !ReferenceEquals(_externalRoadGraph, roadGraph);
            _externalRailGraph = railGraph;
            _externalRoadGraph = roadGraph;
            if (changed) _hasCorridorCenter = false;
        }
    }

    /// <summary>
    /// Polls completed background bakes, uploads finished textures on the main thread, and
    /// schedules a new off-thread raster bake if viewport bounds, scale, layers, or night
    /// lighting shifted past hysteresis. Returns true if the chart needs redrawing.
    /// </summary>
    public bool PollAndSchedule(
        in NavigationChartTerrainRasterizer.RenderRequest req,
        bool largeMap,
        NavigationChartCatalog catalog,
        bool wantCorridors)
    {
        bool dirty = false;

        // 1. Drain finished raster texture upload onto main thread.
        byte[]? uploadBytes = null;
        int uploadSize = 0;
        NavigationChartTerrainRasterizer.RenderRequest uploadReq = default;
        lock (_sync)
        {
            if (_hasPendingUpload && _pendingRgba is not null)
            {
                uploadBytes = _pendingRgba;
                uploadSize = _pendingSize;
                uploadReq = _pendingReq;
                SpotHeightCount = _pendingSpotCount;
                for (int i = 0; i < _pendingSpotCount; i++)
                    _publishedSpotHeights[i] = _pendingSpots[i];
                MinorContourIntervalM = _pendingMinorContourM;
                MajorContourIntervalM = _pendingMajorContourM;
                _hasPendingUpload = false;
            }
        }

        if (uploadBytes is not null && uploadSize > 0)
        {
            if (_gpuImage is null || _gpuSize != uploadSize)
            {
                _gpuImage = Image.CreateFromData(uploadSize, uploadSize, useMipmaps: false, Image.Format.Rgba8, uploadBytes);
                _gpuTexture = ImageTexture.CreateFromImage(_gpuImage);
                _gpuSize = uploadSize;
            }
            else
            {
                _gpuImage.SetData(uploadSize, uploadSize, useMipmaps: false, Image.Format.Rgba8, uploadBytes);
                _gpuTexture!.Update(_gpuImage);
            }

            _publishedReq = uploadReq;
            _hasPublishedTexture = true;
            dirty = true;
        }

        // 2. Drain finished regional rail/road corridors into catalog.
        lock (_sync)
        {
            if (_hasPendingCorridors)
            {
                catalog.SetCorridors(_pendingRailSegs, _pendingRoadSegs);
                _pendingRailSegs = null;
                _pendingRoadSegs = null;
                _hasPendingCorridors = false;
                dirty = true;
            }
        }

        // 3. Schedule raster bake if needed.
        int targetSize = largeMap ? LargeRasterSize : CompactRasterSize;
        bool needBake = NeedsRebake(in req, targetSize);
        if (needBake)
        {
            lock (_sync)
            {
                if (!_bakeInFlight && !_disposed && _uncarvedTerrain is not null)
                {
                    _bakeInFlight = true;
                    _lastRequestedReq = req;
                    _lastRequestedSize = targetSize;
                    _hasRequested = true;
                    NavigationChartTerrainRasterizer.RenderRequest capturedReq = req;
                    int capturedSize = targetSize;
                    Task.Run(() => RunRasterWorker(capturedReq, capturedSize));
                }
            }
        }

        // 4. Lazily schedule local rail/road corridor extraction when zoomed to tactical/sector/ops scale.
        if (wantCorridors && !_isUniversalGlobe && req.HalfExtentMeters <= 170_000.0)
        {
            double focusE = req.CenterEastM;
            double focusN = req.CenterNorthM;
            if (req.UseGlobeGeodetic)
            {
                NavigationChartCatalogBuilder.SafeProjectToLocal(req.CenterLatDeg, req.CenterLonDeg, _origin, out focusE, out focusN);
            }

            bool needCorridors = !_hasCorridorCenter
                || Math.Abs(focusE - _corridorCenterE) > 45_000.0
                || Math.Abs(focusN - _corridorCenterN) > 45_000.0;

            if (needCorridors)
            {
                const double corridorRadiusM = 135_000.0;
                List<string>? railPaths = null;
                List<string>? roadPaths = null;
                if (_structures is not null)
                {
                    railPaths = _structures.FindOverlappingTrafficSidecars("rail.isrn", focusE, focusN, corridorRadiusM);
                    roadPaths = _structures.FindOverlappingTrafficSidecars("roads.isrd", focusE, focusN, corridorRadiusM);
                }
                else if (!string.IsNullOrWhiteSpace(_terrainDirectory))
                {
                    string baseDir = _terrainDirectory.TrimEnd('/');
                    string rPath = $"{baseDir}/traffic/rail.isrn";
                    if (FileAccess.FileExists(rPath)) railPaths = new List<string>(1) { rPath };
                    string rdPath = $"{baseDir}/traffic/roads.isrd";
                    if (FileAccess.FileExists(rdPath)) roadPaths = new List<string>(1) { rdPath };
                }

                lock (_sync)
                {
                    if (!_corridorTaskInFlight && !_disposed)
                    {
                        _corridorTaskInFlight = true;
                        _corridorCenterE = focusE;
                        _corridorCenterN = focusN;
                        _hasCorridorCenter = true;
                        double ce = focusE, cn = focusN;
                        List<string>? rp = railPaths;
                        List<string>? rdp = roadPaths;
                        Task.Run(() => RunCorridorWorker(ce, cn, rp, rdp));
                    }
                }
            }
        }

        return dirty;
    }

    /// <summary>
    /// Samples cached DEM elevation (m MSL) at normalized chart coordinates from the already-baked
    /// raster grid with strictly 0 B allocation and zero disk I/O on the main thread.
    /// </summary>
    public bool TrySampleBakedElevation(double u, double v, out double elevM)
    {
        elevM = double.NaN;
        double[] heights = _publishedHeights;
        int sz = _publishedHeightSize;
        if (!_hasPublishedTexture || sz <= 0 || heights.Length < sz * sz)
            return false;
        if (!double.IsFinite(u) || !double.IsFinite(v) || u < 0.0 || u > 1.0 || v < 0.0 || v > 1.0)
            return false;

        int px = Math.Clamp((int)(u * sz), 0, sz - 1);
        int py = Math.Clamp((int)(v * sz), 0, sz - 1);
        elevM = heights[py * sz + px];
        return double.IsFinite(elevM);
    }

    public void Dispose()
    {
        lock (_sync) { _disposed = true; }
    }

    private bool NeedsRebake(in NavigationChartTerrainRasterizer.RenderRequest req, int targetSize)
    {
        if (!_hasRequested) return true;
        if (_lastRequestedSize != targetSize) return true;
        if (_lastRequestedReq.UseGlobeGeodetic != req.UseGlobeGeodetic) return true;
        if (_lastRequestedReq.ShowRelief != req.ShowRelief) return true;
        if (_lastRequestedReq.ShowContours != req.ShowContours) return true;
        if (_lastRequestedReq.ShowForestAndUrban != req.ShowForestAndUrban) return true;
        if (MathF.Abs(_lastRequestedReq.NightFactor - req.NightFactor) > 0.06f) return true;

        double relZoom = Math.Abs(req.HalfExtentMeters - _lastRequestedReq.HalfExtentMeters)
            / Math.Max(1000.0, _lastRequestedReq.HalfExtentMeters);
        if (relZoom > 0.08) return true;

        double shiftThresh = req.HalfExtentMeters * 0.14;
        if (req.UseGlobeGeodetic)
        {
            double dN = Math.Abs(req.CenterLatDeg - _lastRequestedReq.CenterLatDeg) * 111_132.92;
            double cosLat = Math.Max(0.10, Math.Cos(req.CenterLatDeg * Math.PI / 180.0));
            double dE = Math.Abs(req.CenterLonDeg - _lastRequestedReq.CenterLonDeg) * 111_132.92 * cosLat;
            return dN > shiftThresh || dE > shiftThresh;
        }

        return Math.Abs(req.CenterEastM - _lastRequestedReq.CenterEastM) > shiftThresh
            || Math.Abs(req.CenterNorthM - _lastRequestedReq.CenterNorthM) > shiftThresh;
    }

    private void RunRasterWorker(NavigationChartTerrainRasterizer.RenderRequest req, int size)
    {
        try
        {
            EnsureMasksLoaded();

            ITerrainSource? terrain = _uncarvedTerrain;
            GeodeticTerrain? geo = _geoTerrain;
            if (terrain is null) return;

            NavigationChartTerrainRasterizer.Workspace ws = size == LargeRasterSize ? _largeWs : _compactWs;
            int geoDensity = req.HalfExtentMeters <= 105_000.0 ? GeodeticTerrain.Mid : GeodeticTerrain.Coarse;

            double SampleHeight(double a, double b)
            {
                if (req.UseGlobeGeodetic && geo is not null)
                    return geo.HeightAtLatLon(a, b, geoDensity);
                if (req.UseGlobeGeodetic)
                {
                    NavigationChartCatalogBuilder.SafeProjectToLocal(a, b, _origin, out double le, out double ln);
                    return terrain.HeightAt(le, ln);
                }
                return terrain.HeightAt(a, b);
            }

            byte SampleMask(double a, double b)
            {
                if (_isUniversalGlobe && req.UseGlobeGeodetic && geo is not null)
                {
                    double h = geo.HeightAtLatLon(a, b, geoDensity);
                    return NavTerrainMaskBits.Pack(h <= 0.25, false, 0, 0);
                }

                double e, n;
                if (req.UseGlobeGeodetic)
                    NavigationChartCatalogBuilder.SafeProjectToLocal(a, b, _origin, out e, out n);
                else { e = a; n = b; }

                bool isWater = false;
                bool isPolder = false;
                int forest = 0;
                int urban = 0;

                if (_waterMask is { } wm)
                {
                    WaterClass wc = wm.ClassAt(e, n);
                    if (wc == WaterClass.Land)
                    {
                        isPolder = true;
                    }
                    else if (wc == WaterClass.Water)
                    {
                        // Only let WaterMask force water directly when it has fine local cells (<= 300 m)
                        // or when high-res GeodeticTerrain isn't active; avoids 2-4 km staircase blocks!
                        if (!req.UseGlobeGeodetic || geo is null || wm.CellSize <= 300.0)
                            isWater = true;
                    }
                }

                // Sample continental/regional landcover mask with bilinear smoothing for soft
                // woodland & urban tints (NEVER use coarse 4 km landcover R channel for coastal water!).
                if (_landcoverRgba is { } lc && _landcoverW > 0 && _landcoverHalfExtent > 100.0)
                {
                    double u = (e + _landcoverHalfExtent) / (2.0 * _landcoverHalfExtent);
                    double v = (_landcoverHalfExtent - n) / (2.0 * _landcoverHalfExtent);
                    if (u >= 0.0 && u < 1.0 && v >= 0.0 && v < 1.0)
                    {
                        int gVal = SampleChannelBilinear(lc, _landcoverW, _landcoverH, u, v, 1);
                        if (gVal > 45) forest = Math.Max(forest, (gVal * 7) / 255);
                        int bVal = SampleChannelBilinear(lc, _landcoverW, _landcoverH, u, v, 2);
                        if (bVal > 50) urban = Math.Max(urban, (bVal * 3) / 255);
                    }
                }

                // Sample satellite-fused continental forest canopy with bilinear smoothing.
                if (_canopyRgba is { } can && _canopyW > 0 && _canopyHalfExtent > 100.0)
                {
                    double u = (e + _canopyHalfExtent) / (2.0 * _canopyHalfExtent);
                    double v = (_canopyHalfExtent - n) / (2.0 * _canopyHalfExtent);
                    if (u >= 0.0 && u < 1.0 && v >= 0.0 && v < 1.0)
                    {
                        int cVal = SampleChannelBilinear(can, _canopyW, _canopyH, u, v, 0);
                        if (cVal > 35) forest = Math.Max(forest, (cVal * 7) / 255);
                    }
                }

                if (_canopyEastRgba is { } ce && _canopyEastW > 0
                    && e >= _canopyEastMinE && e < _canopyEastMaxE
                    && n >= _canopyEastMinN && n < _canopyEastMaxN)
                {
                    double u = (e - _canopyEastMinE) / (_canopyEastMaxE - _canopyEastMinE);
                    double v = (_canopyEastMaxN - n) / (_canopyEastMaxN - _canopyEastMinN);
                    int cVal = SampleChannelBilinear(ce, _canopyEastW, _canopyEastH, u, v, 0);
                    if (cVal > 35) forest = Math.Max(forest, (cVal * 7) / 255);
                }

                // In globe mode, classify coastal & open sea cleanly from high-res GeodeticTerrain elevation.
                if (req.UseGlobeGeodetic && geo is not null && !isPolder && !isWater)
                {
                    double h = geo.HeightAtLatLon(a, b, geoDensity);
                    if (h <= 0.25) isWater = true;
                }

                return NavTerrainMaskBits.Pack(isWater, isPolder, forest, urban);
            }

            NavigationChartTerrainRasterizer.Render(ws, in req, SampleHeight, SampleMask);

            // Copy RGBA + heights into staging buffers for lock-free main-thread upload.
            var stagedRgba = new byte[ws.RgbaBytes.Length];
            Buffer.BlockCopy(ws.RgbaBytes, 0, stagedRgba, 0, stagedRgba.Length);

            var stagedHeights = new double[ws.Heights.Length];
            Buffer.BlockCopy(ws.Heights, 0, stagedHeights, 0, stagedHeights.Length * sizeof(double));

            lock (_sync)
            {
                if (_disposed) return;
                _pendingRgba = stagedRgba;
                _pendingSize = size;
                _pendingReq = req;
                _pendingSpotCount = ws.SpotHeightCount;
                for (int i = 0; i < ws.SpotHeightCount; i++)
                    _pendingSpots[i] = ws.SpotHeights[i];
                _pendingMinorContourM = ws.MinorContourIntervalM;
                _pendingMajorContourM = ws.MajorContourIntervalM;
                _publishedHeights = stagedHeights;
                _publishedHeightSize = size;
                _hasPendingUpload = true;
            }
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[navmap] terrain raster bake error: {ex.Message}");
        }
        finally
        {
            lock (_sync) { _bakeInFlight = false; }
        }
    }

    private void EnsureMasksLoaded()
    {
        if (_masksLoaded) return;
        _masksLoaded = true;
        if (_isUniversalGlobe) return;

        try
        {
            string dir = _terrainDirectory;
            if (string.IsNullOrWhiteSpace(dir)) dir = "res://assets/terrain/europe-1944";

            string lcPath = $"{dir.TrimEnd('/')}/landcover.png.bin";
            if (!FileAccess.FileExists(lcPath)) lcPath = "res://assets/terrain/europe-1944/landcover.png.bin";
            if (FileAccess.FileExists(lcPath))
            {
                byte[] bytes = FileAccess.GetFileAsBytes(lcPath);
                var img = new Image();
                if (bytes.Length > 0 && img.LoadPngFromBuffer(bytes) == Error.Ok)
                {
                    if (img.GetWidth() > 512) img.Resize(512, 512, Image.Interpolation.Bilinear);
                    if (img.GetFormat() != Image.Format.Rgba8) img.Convert(Image.Format.Rgba8);
                    _landcoverW = img.GetWidth();
                    _landcoverH = img.GetHeight();
                    _landcoverRgba = img.GetData();
                    _landcoverHalfExtent = lcPath.Contains("normandy-1944", StringComparison.OrdinalIgnoreCase)
                        ? 20_000.0 : 2_000_000.0;
                }
            }

            string canPath = $"{dir.TrimEnd('/')}/forests/canopy.png.bin";
            if (!FileAccess.FileExists(canPath)) canPath = "res://assets/terrain/europe-1944/forests/canopy.png.bin";
            if (FileAccess.FileExists(canPath))
            {
                byte[] bytes = FileAccess.GetFileAsBytes(canPath);
                var img = new Image();
                if (bytes.Length > 0 && img.LoadPngFromBuffer(bytes) == Error.Ok)
                {
                    if (img.GetWidth() > 1024) img.Resize(1024, 1024, Image.Interpolation.Bilinear);
                    if (img.GetFormat() != Image.Format.Rgba8) img.Convert(Image.Format.Rgba8);
                    _canopyW = img.GetWidth();
                    _canopyH = img.GetHeight();
                    _canopyRgba = img.GetData();
                    _canopyHalfExtent = canPath.Contains("normandy-1944", StringComparison.OrdinalIgnoreCase)
                        ? 20_000.0 : 2_000_000.0;
                }
            }

            string eastPath = "res://assets/terrain/europe-1944/forests/canopy_east.png.bin";
            string manifestPath = "res://assets/terrain/europe-1944/forests/manifest.json";
            if (FileAccess.FileExists(eastPath) && FileAccess.FileExists(manifestPath))
            {
                ForestCanopyManifest m = ForestCanopyManifest.Parse(FileAccess.GetFileAsString(manifestPath));
                if (m.CanopyEastRect is { } er)
                {
                    byte[] bytes = FileAccess.GetFileAsBytes(eastPath);
                    var img = new Image();
                    if (bytes.Length > 0 && img.LoadPngFromBuffer(bytes) == Error.Ok)
                    {
                        if (img.GetWidth() > 768) img.Resize(768, 768, Image.Interpolation.Bilinear);
                        if (img.GetFormat() != Image.Format.Rgba8) img.Convert(Image.Format.Rgba8);
                        _canopyEastW = img.GetWidth();
                        _canopyEastH = img.GetHeight();
                        _canopyEastRgba = img.GetData();
                        _canopyEastMinE = er.West;
                        _canopyEastMaxE = er.East;
                        _canopyEastMinN = er.South;
                        _canopyEastMaxN = er.North;
                    }
                }
            }
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[navmap] mask load skipped: {ex.Message}");
        }
    }

    private void RunCorridorWorker(double focusE, double focusN, List<string>? railPaths, List<string>? roadPaths)
    {
        try
        {
            const double radiusM = 135_000.0;
            RailNetworkGraph? rail = _externalRailGraph;
            RoadNetworkGraph? road = _externalRoadGraph;

            if (rail is null && railPaths is { Count: > 0 })
            {
                rail = railPaths.Count == 1
                    ? StructureStreamer.TryLoadRailGraphFile(railPaths[0])
                    : StructureStreamer.TryLoadAndMergeRailGraphs(railPaths);
            }

            if (road is null && roadPaths is { Count: > 0 })
            {
                road = roadPaths.Count == 1
                    ? StructureStreamer.TryLoadRoadGraphFile(roadPaths[0])
                    : StructureStreamer.TryLoadAndMergeRoadGraphs(roadPaths);
            }

            NavCorridorSegment[] railSegs = ExtractRailSegments(rail, focusE, focusN, radiusM, _origin);
            NavCorridorSegment[] roadSegs = ExtractRoadSegments(road, focusE, focusN, radiusM, _origin);

            lock (_sync)
            {
                if (_disposed) return;
                _pendingRailSegs = railSegs;
                _pendingRoadSegs = roadSegs;
                _hasPendingCorridors = true;
            }
        }
        catch (Exception ex)
        {
            GD.PushWarning($"[navmap] corridor extraction skipped: {ex.Message}");
        }
        finally
        {
            lock (_sync) { _corridorTaskInFlight = false; }
        }
    }

    private static NavCorridorSegment[] ExtractRailSegments(
        RailNetworkGraph? graph, double focusE, double focusN, double radiusM, TerrainOrigin origin)
    {
        if (graph is null || graph.EdgeCount == 0) return Array.Empty<NavCorridorSegment>();
        var list = new List<NavCorridorSegment>(1024);
        double minE = focusE - radiusM, maxE = focusE + radiusM;
        double minN = focusN - radiusM, maxN = focusN + radiusM;

        for (int i = 0; i < graph.EdgeCount && list.Count < MaxCorridorSegments; i++)
        {
            ref readonly RailEdge e = ref graph.GetEdge(i);
            if (e.LengthM < 250.0) continue;
            ref readonly RailNode a = ref graph.GetNode((int)e.StartNodeIndex);
            ref readonly RailNode b = ref graph.GetNode((int)e.EndNodeIndex);
            if ((a.EastM < minE && b.EastM < minE) || (a.EastM > maxE && b.EastM > maxE)
                || (a.NorthM < minN && b.NorthM < minN) || (a.NorthM > maxN && b.NorthM > maxN))
                continue;

            int steps = Math.Clamp((int)(e.LengthM / 2_500.0) + 1, 1, 6);
            double prevE = a.EastM, prevN = a.NorthM;
            NavigationChartCatalogBuilder.TryUnprojectToLatLon(origin.Easting + prevE, origin.Northing + prevN, out double prevLat, out double prevLon);

            for (int s = 1; s <= steps && list.Count < MaxCorridorSegments; s++)
            {
                double dist = e.LengthM * (s / (double)steps);
                graph.SampleEdge(i, dist, out RailEdgeSample sample);
                NavigationChartCatalogBuilder.TryUnprojectToLatLon(origin.Easting + sample.EastM, origin.Northing + sample.NorthM, out double curLat, out double curLon);
                list.Add(new NavCorridorSegment(
                    prevE, prevN, sample.EastM, sample.NorthM,
                    prevLat, prevLon, curLat, curLon,
                    ClassKind: (byte)e.TrackClass, IsRail: true));
                prevE = sample.EastM; prevN = sample.NorthM;
                prevLat = curLat; prevLon = curLon;
            }
        }

        return list.ToArray();
    }

    private static NavCorridorSegment[] ExtractRoadSegments(
        RoadNetworkGraph? graph, double focusE, double focusN, double radiusM, TerrainOrigin origin)
    {
        if (graph is null || graph.EdgeCount == 0) return Array.Empty<NavCorridorSegment>();
        var list = new List<NavCorridorSegment>(1024);
        double minE = focusE - radiusM, maxE = focusE + radiusM;
        double minN = focusN - radiusM, maxN = focusN + radiusM;

        for (int i = 0; i < graph.EdgeCount && list.Count < MaxCorridorSegments; i++)
        {
            ref readonly RoadEdge e = ref graph.GetEdge(i);
            if (e.RoadClass == RoadClass.Tertiary) continue; // Keep primary & secondary highways crisp.
            if (e.LengthMeters < 350.0) continue;

            ref readonly RoadVertex v0 = ref graph.GetVertex((int)e.VertexStart);
            ref readonly RoadVertex vLast = ref graph.GetVertex((int)(e.VertexStart + e.VertexCount - 1));
            if ((v0.EastMeters < minE && vLast.EastMeters < minE) || (v0.EastMeters > maxE && vLast.EastMeters > maxE)
                || (v0.NorthMeters < minN && vLast.NorthMeters < minN) || (v0.NorthMeters > maxN && vLast.NorthMeters > maxN))
                continue;

            int stride = Math.Max(1, e.VertexCount / 4);
            double prevE = v0.EastMeters, prevN = v0.NorthMeters;
            NavigationChartCatalogBuilder.TryUnprojectToLatLon(origin.Easting + prevE, origin.Northing + prevN, out double prevLat, out double prevLon);

            for (int k = stride; k < e.VertexCount && list.Count < MaxCorridorSegments; k += stride)
            {
                int idx = k + stride >= e.VertexCount ? e.VertexCount - 1 : k;
                ref readonly RoadVertex vk = ref graph.GetVertex((int)e.VertexStart + idx);
                NavigationChartCatalogBuilder.TryUnprojectToLatLon(origin.Easting + vk.EastMeters, origin.Northing + vk.NorthMeters, out double curLat, out double curLon);
                list.Add(new NavCorridorSegment(
                    prevE, prevN, vk.EastMeters, vk.NorthMeters,
                    prevLat, prevLon, curLat, curLon,
                    ClassKind: (byte)e.RoadClass, IsRail: false));
                prevE = vk.EastMeters; prevN = vk.NorthMeters;
                prevLat = curLat; prevLon = curLon;
                if (idx == e.VertexCount - 1) break;
            }
        }

        return list.ToArray();
    }

    private static int SampleChannelBilinear(byte[] rgba, int w, int h, double u, double v, int channel)
    {
        double fx = Math.Clamp(u * (w - 1), 0.0, w - 1.001);
        double fy = Math.Clamp(v * (h - 1), 0.0, h - 1.001);
        int x0 = (int)fx, y0 = (int)fy;
        int x1 = Math.Min(w - 1, x0 + 1), y1 = Math.Min(h - 1, y0 + 1);
        double tx = fx - x0, ty = fy - y0;

        int i00 = (y0 * w + x0) * 4 + channel;
        int i10 = (y0 * w + x1) * 4 + channel;
        int i01 = (y1 * w + x0) * 4 + channel;
        int i11 = (y1 * w + x1) * 4 + channel;
        if ((uint)i11 >= (uint)rgba.Length) return 0;

        double top = rgba[i00] + (rgba[i10] - rgba[i00]) * tx;
        double bot = rgba[i01] + (rgba[i11] - rgba[i01]) * tx;
        return (int)(top + (bot - top) * ty);
    }

    private static ITerrainSource? UnwrapUncarved(ITerrainSource? source)
    {
        ITerrainSource? cur = source;
        while (cur is not null)
        {
            if (cur is CarvedTerrain carved) { cur = carved.UncarvedBase; continue; }
            if (cur is MountainPatchManager patches) { cur = patches.BaseSource; continue; }
            if (cur is UniversalGlobeTerrainSource universal) { cur = universal.UnderlyingTerrain; continue; }
            break;
        }
        return cur;
    }
}
