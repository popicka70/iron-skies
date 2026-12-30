using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Map;

/// <summary>Right-hand drawer tab inside the Large Military Navigation Map (ADR-0071).</summary>
public enum NavRightDrawerTab : byte
{
    Closed = 0,
    Legend = 1,
    RadioAndOps = 2,
}

/// <summary>
/// Dual-size interactive WW2 military navigation map and cockpit kneeboard panel
/// (ADR-0071 / Specs 0171 &amp; 0172). Replaces the sparse legacy kneeboard with:
/// <list type="bullet">
///   <item><b>Compact Mode (<c>M</c>):</b> cockpit-side topographic chart with relief, contours,
///         waterways, settlements, labeled online sectors, off-chart GCI pointers, clickable
///         controls, hover pictogram tooltips, and an optional side <c>?</c> Pictogram Legend.</item>
///   <item><b>Large Mode (<c>Shift+M</c> or Expand):</b> live full-detail military navigation map
///         with <c>LMB</c> drag scrolling, cursor-anchored wheel zoom, layer toggles, interactive
///         navigation ruler, cursor telemetry, and a collapsible <c>Legend</c> / <c>Radio &amp; Ops</c>
///         drawer.</item>
/// </list>
/// </summary>
public sealed partial class NavigationChartPanel : Control
{
    private const float CompactBaseW = 404.0f;
    private const float CompactBaseH = 498.0f;
    private const float CompactPopoverW = 304.0f;
    private const float CompactMarginRight = 18.0f;
    private const float CompactMarginTop = 76.0f;
    private const int MaxEntities = 64;
    private const int MaxRadioLogEntries = 24;

    private readonly NavigationChartViewportModel _vp = new();
    private readonly NavigationChartTerrainBaker _baker = new();
    private readonly NavigationChartRenderer _renderer = new();
    private readonly NavigationChartLegendDrawer _drawer = new();
    private NavigationChartCatalog _catalog = new();

    private readonly KneeboardEntityInput[] _entities = new KneeboardEntityInput[MaxEntities];
    private int _entityCount;

    private readonly List<NavRadioLogEntry> _radioLog = new(MaxRadioLogEntries);
    private readonly Dictionary<string, OnlineBriefingAirfield> _onlineBriefingById = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, OnlineLogisticsAirfield> _onlineLogisticsById = new(StringComparer.OrdinalIgnoreCase);

    private KneeboardAirfieldEntry[] _airfields = Array.Empty<KneeboardAirfieldEntry>();
    private string _aircraftTitle = string.Empty;
    private string _playerCoalition = string.Empty;

    private OnlineBriefingPacket? _onlineBriefing;
    private OnlineFrontlinePacket? _onlineFrontline;
    private OnlineObjectivePacket? _onlineObjectives;
    private OnlineLogisticsStatePacket? _onlineLogistics;
    private IReadOnlyList<OnlineGciSectorAlert>? _onlineGciAlerts;

    private KneeboardPlayerSnapshot _lastSnapshot;
    private KneeboardPalette _palette = KneeboardMapModel.EvaluatePalette(25.0);
    private KneeboardWindBarb _windBarb;

    private Font _font = null!;
    private Vector2 _viewportSize = new(1280.0f, 720.0f);
    private float _hudScale = 1.0f;
    private float _bottomReservePx;
    private bool _mouseCapturedByGunner;

    // UI state (Compact popover & Large drawer).
    private bool _compactLegendOpen;
    private NavRightDrawerTab _largeDrawerTab = NavRightDrawerTab.Legend;
    private float _legendScrollY;
    private float _radioScrollY;

    // Interactive pointer state.
    private Vector2 _pointerLocal = new(-1000.0f, -1000.0f);
    private bool _pointerInside;
    private bool _isPanning;
    private Vector2 _panPrevLocal;
    private double _lastClickMs;
    private Vector2 _lastClickPos;
    private bool _hasHoverHit;
    private NavHitTarget _hoverHit;

    // Cached layout rects (computed on every layout/draw pass, 0 B).
    private Rect2 _panelRect;
    private Rect2 _popoverRect;
    private Rect2 _chartRect;
    private Rect2 _drawerRect;
    private Rect2 _drawerBodyRect;

    // Clickable button hit rects.
    private Rect2 _btnZoomOutRect;
    private Rect2 _btnZoomInRect;
    private Rect2 _btnLegendRect;
    private Rect2 _btnExpandOrCompactRect;
    private Rect2 _btnCenterRect;
    private Rect2 _btnAoFitRect;
    private Rect2 _btnMeasureRect;
    private Rect2 _btnRadioTabRect;
    private Rect2 _btnCloseRect;
    private readonly Rect2[] _layerChipRects = new Rect2[7];

    private static readonly NavMapLayers[] LayerChipOrder =
    [
        NavMapLayers.Relief,
        NavMapLayers.Water,
        NavMapLayers.RailAndRoads,
        NavMapLayers.Places,
        NavMapLayers.Airfields,
        NavMapLayers.Tactical,
        NavMapLayers.Grid,
    ];

    private static readonly string[] LayerChipKeys =
    [
        "navmap.layer.relief",
        "navmap.layer.water",
        "navmap.layer.rail_roads",
        "navmap.layer.places",
        "navmap.layer.airfields",
        "navmap.layer.tactical",
        "navmap.layer.grid",
    ];

    private static readonly string[] LayerChipFallbacks =
    [
        "Relief", "Water", "Rail/Rd", "Places", "Airfields", "Tactical", "Grid",
    ];

    /// <summary>Raised whenever the user presses LMB on any part of this map UI (arms Spec 0170 latch).</summary>
    public event Action? PointerInteractionStarted;

    /// <summary>Raised whenever the panel enters or leaves Large military map mode.</summary>
    public event Action<bool>? LargeModeChanged;

    public NavMapDisplayMode DisplayMode => _vp.DisplayMode;
    public bool IsCompactOpen => _vp.DisplayMode == NavMapDisplayMode.Compact;
    public bool IsLargeOpen => _vp.DisplayMode == NavMapDisplayMode.Large;
    public bool IsAnyOpen => _vp.DisplayMode != NavMapDisplayMode.Hidden;
    public bool IsCompactLegendOpen => _compactLegendOpen;
    public NavRightDrawerTab LargeDrawerTab => _largeDrawerTab;
    public bool IsPointerOverPanel => IsAnyOpen && _pointerInside && IsPointInsideInteractiveBounds(_pointerLocal);

    public override void _Ready()
    {
        _font = ThemeDB.FallbackFont;
        AnchorLeft = 0.0f;
        AnchorTop = 0.0f;
        AnchorRight = 1.0f;
        AnchorBottom = 1.0f;
        MouseFilter = MouseFilterEnum.Ignore;
        Visible = false;
    }

    public override void _ExitTree()
    {
        _baker.Dispose();
    }

    public void Configure(
        string aircraftDisplayName,
        KneeboardAirfieldEntry[] airfields,
        TerrainOrigin origin,
        RiverData? localRivers = null)
    {
        _aircraftTitle = aircraftDisplayName ?? string.Empty;
        _airfields = airfields ?? Array.Empty<KneeboardAirfieldEntry>();
        _catalog = NavigationChartCatalogBuilder.Build(origin, localRivers);
        _vp.ResetTrail();
        QueueRedraw();
    }

    public void SetTerrainSource(
        ITerrainSource? terrainSource,
        WaterMask? waterMask,
        string terrainDirectory,
        TerrainOrigin origin,
        RailNetworkGraph? railGraph = null,
        RoadNetworkGraph? roadGraph = null,
        StructureStreamer? structures = null)
    {
        _baker.Configure(terrainSource, waterMask, terrainDirectory, origin, railGraph, roadGraph, structures);
    }

    public void SetTrafficGraphs(RailNetworkGraph? railGraph, RoadNetworkGraph? roadGraph, StructureStreamer? structures = null)
    {
        _baker.SetExternalGraphs(railGraph, roadGraph);
        if (structures is not null) _baker.SetStructureStreamer(structures);
    }

    public void SetOnlineBriefing(OnlineBriefingPacket? briefing, string? playerCoalition)
    {
        _onlineBriefing = briefing;
        _playerCoalition = playerCoalition ?? string.Empty;
        _onlineBriefingById.Clear();
        if (briefing is not null)
        {
            for (int i = 0; i < briefing.Airfields.Count; i++)
            {
                OnlineBriefingAirfield af = briefing.Airfields[i];
                _onlineBriefingById[af.AirfieldId] = af;
            }
        }
        QueueRedraw();
    }

    public void SetOnlineOperationOverlay(
        OnlineFrontlinePacket? frontline,
        OnlineObjectivePacket? objectives,
        string? playerCoalition,
        IReadOnlyList<OnlineGciSectorAlert>? gciAlerts = null)
    {
        _onlineFrontline = frontline;
        _onlineObjectives = objectives;
        if (!string.IsNullOrEmpty(playerCoalition)) _playerCoalition = playerCoalition;
        _onlineGciAlerts = gciAlerts;
        if (IsAnyOpen) QueueRedraw();
    }

    public void SetOnlineLogisticsOverlay(OnlineLogisticsStatePacket? logistics)
    {
        _onlineLogistics = logistics;
        _onlineLogisticsById.Clear();
        if (logistics is not null)
        {
            for (int i = 0; i < logistics.Airfields.Count; i++)
            {
                _onlineLogisticsById[logistics.Airfields[i].AirfieldId] = logistics.Airfields[i];
            }
        }
        if (IsAnyOpen) QueueRedraw();
    }

    public void PushRadioLogEntry(in NavRadioLogEntry entry)
    {
        if (_radioLog.Count >= MaxRadioLogEntries)
        {
            _radioLog.RemoveAt(0);
        }
        _radioLog.Add(entry);
        if (IsLargeOpen && _largeDrawerTab == NavRightDrawerTab.RadioAndOps)
        {
            QueueRedraw();
        }
    }

    public void ClearRadioLog()
    {
        _radioLog.Clear();
        if (IsLargeOpen) QueueRedraw();
    }

    public void BeginEntities() => _entityCount = 0;

    public void AddEntity(in KneeboardEntityInput entity)
    {
        if (_entityCount < MaxEntities)
        {
            _entities[_entityCount++] = entity;
        }
    }

    public void SetDisplayMode(NavMapDisplayMode mode)
    {
        bool wasLarge = IsLargeOpen;
        _vp.SetDisplayMode(mode);
        if (mode == NavMapDisplayMode.Hidden)
        {
            _isPanning = false;
            _hasHoverHit = false;
        }

        Visible = mode != NavMapDisplayMode.Hidden;
        UpdateMouseFilter();
        bool isLarge = IsLargeOpen;
        if (wasLarge != isLarge) LargeModeChanged?.Invoke(isLarge);
        QueueRedraw();
    }

    public void ToggleCompact()
    {
        bool wasLarge = IsLargeOpen;
        _vp.ToggleCompact();
        Visible = IsAnyOpen;
        UpdateMouseFilter();
        if (wasLarge != IsLargeOpen) LargeModeChanged?.Invoke(IsLargeOpen);
        QueueRedraw();
    }

    public void ToggleLarge()
    {
        bool wasLarge = IsLargeOpen;
        _vp.ToggleLarge();
        Visible = IsAnyOpen;
        UpdateMouseFilter();
        if (wasLarge != IsLargeOpen) LargeModeChanged?.Invoke(IsLargeOpen);
        QueueRedraw();
    }

    public void CloseLarge()
    {
        if (!IsLargeOpen) return;
        SetDisplayMode(NavMapDisplayMode.Hidden);
    }

    public void SetLegendOpen(bool open)
    {
        if (IsLargeOpen)
        {
            _largeDrawerTab = open ? NavRightDrawerTab.Legend : NavRightDrawerTab.Closed;
        }
        else
        {
            _compactLegendOpen = open;
        }
        QueueRedraw();
    }

    public void SetRightDrawerTab(NavRightDrawerTab tab)
    {
        _largeDrawerTab = tab;
        QueueRedraw();
    }

    public void SetZoomHalfExtent(double halfExtentMeters, bool forLarge)
    {
        _vp.SetZoomHalfExtent(halfExtentMeters, forLarge);
        QueueRedraw();
    }

    public void SetZoomScale(KneeboardZoomScale legacyScale)
    {
        double half = legacyScale switch
        {
            KneeboardZoomScale.Approach => 10_000.0,
            KneeboardZoomScale.Sector => 65_000.0,
            _ => 160_000.0,
        };
        _vp.SetZoomHalfExtent(half, forLarge: false);
        QueueRedraw();
    }

    public bool ZoomIn()
    {
        bool changed = _vp.ZoomInStep();
        if (changed) QueueRedraw();
        return changed;
    }

    public bool ZoomOut()
    {
        bool changed = _vp.ZoomOutStep();
        if (changed) QueueRedraw();
        return changed;
    }

    public void RefreshPlacement(float hudScale, Vector2 viewportSize, float bottomReservePx = 0.0f)
    {
        _hudScale = Mathf.Clamp(hudScale, 0.8f, 1.5f);
        _viewportSize = viewportSize.X > 100.0f ? viewportSize : new Vector2(1280.0f, 720.0f);
        _bottomReservePx = MathF.Max(0.0f, bottomReservePx);
        if (!IsAnyOpen) return;
        Position = Vector2.Zero;
        Size = _viewportSize;
        ComputeLayout();
        QueueRedraw();
    }

    public void FitOnlineAo()
    {
        if (_onlineBriefing is { } b)
        {
            double aspect = _chartRect.Size.Y > 10.0f ? _chartRect.Size.X / _chartRect.Size.Y : 1.35;
            _vp.FitGeoBounds(b.AoBounds.MinLat, b.AoBounds.MaxLat, b.AoBounds.MinLon, b.AoBounds.MaxLon, aspect);
            QueueRedraw();
        }
    }

    public void SyncFrom(
        in KneeboardPlayerSnapshot snapshot,
        float hudScale,
        Vector2 viewportSize,
        float bottomReservePx = 0.0f,
        bool mouseCapturedByGunner = false)
    {
        _lastSnapshot = snapshot;
        _hudScale = Mathf.Clamp(hudScale, 0.8f, 1.5f);
        _viewportSize = viewportSize.X > 100.0f ? viewportSize : new Vector2(1280.0f, 720.0f);
        _bottomReservePx = MathF.Max(0.0f, bottomReservePx);
        _mouseCapturedByGunner = mouseCapturedByGunner;

        _vp.UpdatePlayer(
            snapshot.EastM, snapshot.NorthM,
            snapshot.LatDeg, snapshot.LonDeg,
            snapshot.UseGlobeGeodetic,
            snapshot.HeadingDeg, snapshot.SpeedMs);

        float night = KneeboardMapModel.ComputeNightFactor(snapshot.SunElevationDeg);
        _palette = KneeboardMapModel.EvaluatePalette(snapshot.SunElevationDeg);
        _windBarb = KneeboardMapModel.ComputeWindBarb(snapshot.WindFromHeadingDeg, snapshot.WindSpeedMs);

        bool visibleNow = IsAnyOpen;
        Visible = visibleNow;
        if (!visibleNow)
        {
            MouseFilter = MouseFilterEnum.Ignore;
            return;
        }

        Position = Vector2.Zero;
        Size = _viewportSize;
        ComputeLayout();
        UpdateMouseFilter();

        // Schedule / drain background topographic raster & regional corridors.
        double aspect = _chartRect.Size.Y > 1.0f ? _chartRect.Size.X / _chartRect.Size.Y : 1.0;
        double halfBake = _vp.ActiveHalfExtentMeters * Math.Max(1.0, aspect);
        var req = new NavigationChartTerrainRasterizer.RenderRequest(
            _vp.CenterEastM,
            _vp.CenterNorthM,
            _vp.CenterLatDeg,
            _vp.CenterLonDeg,
            halfBake,
            _vp.UseGlobeGeodetic,
            NightFactor: night,
            ShowRelief: _vp.HasLayer(NavMapLayers.Relief),
            ShowContours: _vp.HasLayer(NavMapLayers.Relief),
            ShowForestAndUrban: _vp.HasLayer(NavMapLayers.Relief));

        _baker.PollAndSchedule(in req, IsLargeOpen, _catalog, wantCorridors: _vp.HasLayer(NavMapLayers.RailAndRoads));
        QueueRedraw();
    }

    private void ComputeLayout()
    {
        if (IsLargeOpen)
        {
            float padX = MathF.Max(22.0f, _viewportSize.X * 0.055f);
            float padY = MathF.Max(20.0f, _viewportSize.Y * 0.055f);
            float w = MathF.Max(640.0f, _viewportSize.X - padX * 2.0f);
            float h = MathF.Max(460.0f, _viewportSize.Y - padY * 2.0f);
            _panelRect = new Rect2((_viewportSize.X - w) * 0.5f, (_viewportSize.Y - h) * 0.5f, w, h);
            _popoverRect = default;

            const float topBarH = 38.0f;
            const float chipBarH = 28.0f;
            const float statusBarH = 28.0f;
            const float innerPad = 8.0f;

            float contentTop = _panelRect.Position.Y + topBarH + chipBarH + 2.0f;
            float contentBottom = _panelRect.End.Y - statusBarH - 2.0f;
            float contentH = MathF.Max(180.0f, contentBottom - contentTop);

            bool showDrawer = _largeDrawerTab != NavRightDrawerTab.Closed && w >= 780.0f;
            float drawerW = showDrawer ? MathF.Min(332.0f, w * 0.30f) : 0.0f;
            float chartW = w - innerPad * 2.0f - (showDrawer ? drawerW + 8.0f : 0.0f);

            _chartRect = new Rect2(_panelRect.Position.X + innerPad, contentTop, MathF.Max(200.0f, chartW), contentH);
            if (showDrawer)
            {
                _drawerRect = new Rect2(_chartRect.End.X + 8.0f, contentTop, drawerW, contentH);
                _drawerBodyRect = new Rect2(_drawerRect.Position.X, _drawerRect.Position.Y + 28.0f, _drawerRect.Size.X, MathF.Max(60.0f, _drawerRect.Size.Y - 28.0f));
            }
            else
            {
                _drawerRect = default;
                _drawerBodyRect = default;
            }
        }
        else
        {
            float scale = _hudScale;
            float maxH = MathF.Max(280.0f, _viewportSize.Y - CompactMarginTop - _bottomReservePx - 14.0f);
            float h = MathF.Min(CompactBaseH * scale, maxH);
            float w = CompactBaseW * (h / CompactBaseH);
            float x = MathF.Max(10.0f, _viewportSize.X - w - CompactMarginRight);
            float y = CompactMarginTop;
            _panelRect = new Rect2(x, y, w, h);

            float hdrH = 30.0f;
            float telH = 22.0f;
            float ftrH = 26.0f;
            float pad = 10.0f;
            float chW = w - pad * 2.0f;
            float chH = MathF.Max(140.0f, h - hdrH - telH - ftrH - pad * 2.0f);
            _chartRect = new Rect2(x + pad, y + hdrH + telH + 4.0f, chW, chH);

            if (_compactLegendOpen)
            {
                float popW = MathF.Min(CompactPopoverW, MathF.Max(210.0f, x - 16.0f));
                _popoverRect = new Rect2(x - popW - 8.0f, y, popW, h);
                _drawerRect = _popoverRect;
                _drawerBodyRect = new Rect2(_popoverRect.Position.X, _popoverRect.Position.Y + 28.0f, _popoverRect.Size.X, _popoverRect.Size.Y - 32.0f);
            }
            else
            {
                _popoverRect = default;
                _drawerRect = default;
                _drawerBodyRect = default;
            }
        }
    }

    public override void _Draw()
    {
        if (!IsAnyOpen) return;

        if (IsLargeOpen)
        {
            // Subtle vignette backdrop keeping outer sky dimly visible while live flight continues.
            DrawRect(new Rect2(Vector2.Zero, _viewportSize), new Color(0.02f, 0.03f, 0.04f, 0.42f));
            DrawLargeFrame();
        }
        else
        {
            DrawCompactFrame();
        }

        DrawChartContent();

        if (IsLargeOpen && _drawerRect.Size.X > 10.0f)
        {
            DrawLargeRightDrawer();
        }
        else if (!IsLargeOpen && _compactLegendOpen && _popoverRect.Size.X > 10.0f)
        {
            DrawCompactLegendPopover();
        }

        // Hover Pictogram Inspector Tooltip drawn on top of everything.
        if (_hasHoverHit && !_isPanning)
        {
            Rect2 tipBounds = new(Vector2.Zero, _viewportSize);
            _drawer.DrawHoverTooltip(this, _font, tipBounds, _pointerLocal, in _hoverHit, _vp, _renderer, in _palette);
        }
    }

    private void DrawCompactFrame()
    {
        Color bezel = NavigationChartRenderer.ToColor(_palette.BezelBackground);
        Color border = NavigationChartRenderer.ToColor(_palette.BezelBorder);
        Color rule = NavigationChartRenderer.ToColor(_palette.InnerRule);
        Color hdr = NavigationChartRenderer.ToColor(_palette.HeaderText);
        Color tel = NavigationChartRenderer.ToColor(_palette.HeaderSubtext);

        DrawRect(_panelRect, bezel);
        DrawRect(_panelRect, border, filled: false, width: 1.5f);

        float x = _panelRect.Position.X;
        float y = _panelRect.Position.Y;
        float w = _panelRect.Size.X;

        // Top header + clickable buttons: [-], [+], [?], [FS].
        float btnH = 20.0f;
        float by = y + 5.0f;
        float bx = _panelRect.End.X - 8.0f;

        _btnExpandOrCompactRect = new Rect2(bx - 30.0f, by, 30.0f, btnH); bx -= 34.0f;
        _btnLegendRect = new Rect2(bx - 22.0f, by, 22.0f, btnH); bx -= 26.0f;
        _btnZoomInRect = new Rect2(bx - 22.0f, by, 22.0f, btnH); bx -= 26.0f;
        _btnZoomOutRect = new Rect2(bx - 22.0f, by, 22.0f, btnH); bx -= 26.0f;

        NavZoomPreset preset = _vp.NearestPreset();
        string title = string.IsNullOrWhiteSpace(_aircraftTitle) ? "MAP" : _aircraftTitle;
        string hdrText = $"{title} · {preset.ScaleLabel}";
        DrawString(_font, new Vector2(x + 10.0f, y + 19.0f), hdrText, HorizontalAlignment.Left, MathF.Max(60.0f, bx - x - 12.0f), 11, hdr);

        DrawButton(_btnZoomOutRect, "-", active: false);
        DrawButton(_btnZoomInRect, "+", active: false);
        DrawButton(_btnLegendRect, "?", active: _compactLegendOpen);
        DrawButton(_btnExpandOrCompactRect, TrOrFallback("navmap.btn.expand_short", "MAP"), active: false);

        DrawLine(new Vector2(x + 8.0f, y + 30.0f), new Vector2(_panelRect.End.X - 8.0f, y + 30.0f), rule, 1.0f);

        // Telemetry row.
        double iasKt = _lastSnapshot.SpeedMs * 1.943844;
        string telText = string.Create(CultureInfo.InvariantCulture,
            $"HDG {(int)Math.Round(_vp.PlayerHeadingDeg) % 360:000}°   {iasKt:0} kt   {_lastSnapshot.AltitudeMslM:0} m MSL   AGL {Math.Max(0.0, _lastSnapshot.AltitudeAglM):0} m");
        DrawString(_font, new Vector2(x + 10.0f, y + 46.0f), telText, HorizontalAlignment.Left, w - 20.0f, 10, tel);

        // Footer bar.
        float fy = _chartRect.End.Y + 4.0f;
        DrawLine(new Vector2(x + 8.0f, fy), new Vector2(_panelRect.End.X - 8.0f, fy), rule, 1.0f);
        string footer = TrOrFallback("navmap.footer_compact", "[M] Hide · [Shift+M] Large Map · [?] Legend · Hover icons");
        DrawString(_font, new Vector2(x + 10.0f, fy + 16.0f), footer, HorizontalAlignment.Left, w - 20.0f, 9, tel);
    }

    private void DrawLargeFrame()
    {
        Color bezel = NavigationChartRenderer.ToColor(_palette.BezelBackground);
        Color border = NavigationChartRenderer.ToColor(_palette.BezelBorder);
        Color rule = NavigationChartRenderer.ToColor(_palette.InnerRule);
        Color hdr = NavigationChartRenderer.ToColor(_palette.HeaderText);
        Color tel = NavigationChartRenderer.ToColor(_palette.HeaderSubtext);

        DrawRect(_panelRect, bezel);
        DrawRect(_panelRect, border, filled: false, width: 1.8f);

        float x = _panelRect.Position.X;
        float y = _panelRect.Position.Y;
        float w = _panelRect.Size.X;

        // 1. Top Command Bar.
        float btnH = 24.0f;
        float by = y + 7.0f;
        float rx = _panelRect.End.X - 10.0f;

        _btnCloseRect = AllocRightButton(ref rx, by, 28.0f, btnH);
        _btnExpandOrCompactRect = AllocRightButton(ref rx, by, 72.0f, btnH);
        _btnRadioTabRect = AllocRightButton(ref rx, by, 92.0f, btnH);
        _btnLegendRect = AllocRightButton(ref rx, by, 76.0f, btnH);
        _btnMeasureRect = AllocRightButton(ref rx, by, 74.0f, btnH);
        _btnAoFitRect = _onlineBriefing is not null ? AllocRightButton(ref rx, by, 58.0f, btnH) : default;
        _btnCenterRect = AllocRightButton(ref rx, by, 64.0f, btnH);
        _btnZoomInRect = AllocRightButton(ref rx, by, 26.0f, btnH);
        _btnZoomOutRect = AllocRightButton(ref rx, by, 26.0f, btnH);

        double iasKt = _lastSnapshot.SpeedMs * 1.943844;
        string mapTitle = TrOrFallback("navmap.title_large", "MILITARY NAVIGATION CHART");
        string titleLine = string.Create(CultureInfo.InvariantCulture,
            $"{mapTitle}  |  {_aircraftTitle}  ·  HDG {(int)Math.Round(_vp.PlayerHeadingDeg) % 360:000}°  ·  {iasKt:0} kt  ·  {_lastSnapshot.AltitudeMslM:0} m");
        DrawString(_font, new Vector2(x + 12.0f, y + 23.0f), titleLine, HorizontalAlignment.Left, MathF.Max(80.0f, rx - x - 18.0f), 12, hdr);

        DrawButton(_btnZoomOutRect, "-", false);
        DrawButton(_btnZoomInRect, "+", false);
        DrawButton(_btnCenterRect, TrOrFallback("navmap.btn.center", "Center"), active: !_vp.FollowOwnship);
        if (_onlineBriefing is not null)
            DrawButton(_btnAoFitRect, TrOrFallback("navmap.btn.ao_fit", "AO Fit"), false);
        DrawButton(_btnMeasureRect, TrOrFallback("navmap.btn.measure", "Measure"), active: _vp.RulerModeActive);
        DrawButton(_btnLegendRect, "? " + TrOrFallback("navmap.btn.legend", "Legend"), active: _largeDrawerTab == NavRightDrawerTab.Legend);
        DrawButton(_btnRadioTabRect, TrOrFallback("navmap.btn.radio_ops", "Radio & Ops"), active: _largeDrawerTab == NavRightDrawerTab.RadioAndOps);
        DrawButton(_btnExpandOrCompactRect, TrOrFallback("navmap.btn.compact", "Compact"), false);
        DrawButton(_btnCloseRect, "X", false);

        DrawLine(new Vector2(x + 8.0f, y + 37.0f), new Vector2(_panelRect.End.X - 8.0f, y + 37.0f), rule, 1.0f);

        // 2. Layer Toggle Chip Bar + Contour Interval Info.
        float cy = y + 41.0f;
        float cx = x + 10.0f;
        for (int i = 0; i < LayerChipOrder.Length; i++)
        {
            string lbl = TrOrFallback(LayerChipKeys[i], LayerChipFallbacks[i]);
            float cw = MathF.Max(52.0f, _font.GetStringSize(lbl, HorizontalAlignment.Left, -1.0f, 10).X + 14.0f);
            _layerChipRects[i] = new Rect2(cx, cy, cw, 20.0f);
            DrawButton(_layerChipRects[i], lbl, active: _vp.HasLayer(LayerChipOrder[i]), fontSize: 10);
            cx += cw + 5.0f;
        }

        string followTag = _vp.FollowOwnship
            ? TrOrFallback("navmap.cursor.follow", "FOLLOW")
            : TrOrFallback("navmap.cursor.panned", "FREE PAN");
        string ciInfo = string.Create(CultureInfo.InvariantCulture,
            $"CI {_baker.MinorContourIntervalM:0}m / {_baker.MajorContourIntervalM:0}m  ·  {_vp.NearestPreset().ScaleLabel}  ·  {followTag}");
        float infoW = MathF.Max(80.0f, _panelRect.End.X - cx - 14.0f);
        DrawString(_font, new Vector2(cx + 4.0f, cy + 14.0f), ciInfo, HorizontalAlignment.Right, infoW, 10, tel);

        // 3. Bottom Cursor Telemetry Bar.
        float sy = _panelRect.End.Y - 26.0f;
        DrawLine(new Vector2(x + 8.0f, sy), new Vector2(_panelRect.End.X - 8.0f, sy), rule, 1.0f);

        string statusText = BuildBottomStatusTelemetry();
        DrawString(_font, new Vector2(x + 12.0f, sy + 18.0f), statusText, HorizontalAlignment.Left, w - 24.0f, 11, hdr);
    }

    private void DrawChartContent()
    {
        _renderer.BeginFrame();
        _renderer.DrawTerrainRaster(this, _chartRect, _vp, _baker, in _palette);
        _renderer.DrawCoastlines(this, _chartRect, _vp, in _palette);
        _renderer.DrawRivers(this, _font, _chartRect, _vp, _catalog, in _palette, IsLargeOpen);
        _renderer.DrawRailAndRoads(this, _chartRect, _vp, _catalog, in _palette, IsLargeOpen);
        _renderer.DrawGridAndRangeRings(this, _font, _chartRect, _vp, in _palette, IsLargeOpen);
        _renderer.DrawSpotHeights(this, _font, _chartRect, _vp, _baker, in _palette, IsLargeOpen);
        bool onlineOverlayActive = _onlineBriefing is not null || _onlineObjectives is not null;
        _renderer.DrawPlaces(this, _font, _chartRect, _vp, _catalog, in _palette, IsLargeOpen, hideStrategicFacilities: onlineOverlayActive);
        _renderer.DrawAirfields(this, _font, _chartRect, _vp, _airfields, _onlineBriefingById, _onlineLogisticsById, _playerCoalition, in _palette, IsLargeOpen);
        _renderer.DrawOnlineOverlays(
            this, _font, _chartRect, _vp,
            _onlineFrontline?.Sectors,
            _onlineObjectives?.StaticTargets,
            _onlineObjectives?.DynamicTasks,
            _onlineGciAlerts,
            _onlineLogistics,
            _playerCoalition,
            in _palette,
            IsLargeOpen);
        _renderer.DrawEntitiesAndPlayer(this, _chartRect, _vp, _entities.AsSpan(0, _entityCount), in _palette);

        if (IsLargeOpen)
        {
            bool pointerInChart = _pointerInside && _chartRect.HasPoint(_pointerLocal);
            double hu = pointerInChart ? (_pointerLocal.X - _chartRect.Position.X) / Math.Max(1.0, _chartRect.Size.X) : 0.5;
            double hv = pointerInChart ? (_pointerLocal.Y - _chartRect.Position.Y) / Math.Max(1.0, _chartRect.Size.Y) : 0.5;
            double aspect = _chartRect.Size.X / Math.Max(1.0, _chartRect.Size.Y);
            NavRulerMeasurement ruler = _vp.EvaluateRuler(hu, hv, aspect, pointerInChart);
            _renderer.DrawNavigationRuler(this, _font, _chartRect, _vp, in ruler, in _palette);
        }

        string calmLbl = LocalizationService.Catalog.ContainsKey("kneeboard.wind_calm")
            ? LocalizationService.Tr("kneeboard.wind_calm") : "CALM";
        _renderer.DrawWindBarbWidget(this, _font, _chartRect, in _windBarb, in _palette, calmLbl);
        DrawGraphicScaleBar();

        // Crisp chart frame border.
        DrawRect(_chartRect, NavigationChartRenderer.ToColor(_palette.BezelBorder), filled: false, width: 1.4f);

        // Refresh hover hit right after all hit targets were registered for this frame.
        if (_pointerInside && _chartRect.HasPoint(_pointerLocal) && !_isPanning)
        {
            _hasHoverHit = _renderer.TryPickHover(_pointerLocal, out _hoverHit);
        }
        else
        {
            _hasHoverHit = false;
        }
    }

    private void DrawGraphicScaleBar()
    {
        float pxPerKm = _chartRect.Size.Y / (float)(2.0 * _vp.ActiveHalfExtentMeters * 0.001);
        double barKm = _vp.ActiveHalfExtentMeters switch
        {
            <= 15_000.0 => 2.0,
            <= 40_000.0 => 10.0,
            <= 100_000.0 => 20.0,
            <= 240_000.0 => 50.0,
            _ => 100.0,
        };
        float barPx = Math.Clamp((float)barKm * pxPerKm, 36.0f, 130.0f);
        float bx = _chartRect.Position.X + 10.0f;
        float by = _chartRect.End.Y - 18.0f;
        Color bg = NavigationChartRenderer.ToColor(_palette.ChartBackground); bg.A = 0.88f;
        Color ink = NavigationChartRenderer.ToColor(_palette.WindText);
        Color rule = NavigationChartRenderer.ToColor(_palette.InnerRule);

        DrawRect(new Rect2(bx - 5.0f, by - 12.0f, barPx + 46.0f, 22.0f), bg);
        DrawRect(new Rect2(bx - 5.0f, by - 12.0f, barPx + 46.0f, 22.0f), rule, filled: false, width: 1.0f);
        DrawLine(new Vector2(bx, by + 2.0f), new Vector2(bx + barPx, by + 2.0f), ink, 2.0f);
        DrawLine(new Vector2(bx, by - 2.0f), new Vector2(bx, by + 4.0f), ink, 1.5f);
        DrawLine(new Vector2(bx + barPx * 0.5f, by - 1.0f), new Vector2(bx + barPx * 0.5f, by + 4.0f), ink, 1.2f);
        DrawLine(new Vector2(bx + barPx, by - 2.0f), new Vector2(bx + barPx, by + 4.0f), ink, 1.5f);
        DrawString(_font, new Vector2(bx + barPx + 5.0f, by + 5.0f),
            string.Create(CultureInfo.InvariantCulture, $"{barKm:0} km"), HorizontalAlignment.Left, 36.0f, 9, ink);
    }

    private void DrawLargeRightDrawer()
    {
        Color bg = NavigationChartRenderer.ToColor(_palette.BezelBackground);
        Color rule = NavigationChartRenderer.ToColor(_palette.InnerRule);
        Color hdr = NavigationChartRenderer.ToColor(_palette.HeaderText);
        DrawRect(_drawerRect, bg);
        DrawRect(_drawerRect, rule, filled: false, width: 1.2f);

        string title = _largeDrawerTab == NavRightDrawerTab.Legend
            ? TrOrFallback("navmap.btn.legend", "Pictogram Legend")
            : TrOrFallback("navmap.btn.radio_ops", "Radio & Ops");
        DrawString(_font, new Vector2(_drawerRect.Position.X + 10.0f, _drawerRect.Position.Y + 19.0f),
            title.ToUpperInvariant(), HorizontalAlignment.Left, _drawerRect.Size.X - 20.0f, 11, hdr);
        DrawLine(new Vector2(_drawerRect.Position.X + 6.0f, _drawerRect.Position.Y + 26.0f),
            new Vector2(_drawerRect.End.X - 6.0f, _drawerRect.Position.Y + 26.0f), rule, 1.0f);

        bool onlineActive = _onlineBriefing is not null || _onlineFrontline is not null || _onlineGciAlerts is { Count: > 0 };
        if (_largeDrawerTab == NavRightDrawerTab.Legend)
        {
            _drawer.DrawLegendBody(this, _font, _drawerBodyRect, _legendScrollY, onlineActive, _renderer, in _palette);
            DrawScrollIndicator(_drawerBodyRect, _legendScrollY, _drawer.LegendContentHeight);
        }
        else
        {
            _drawer.DrawRadioAndOpsBody(
                this, _font, _drawerBodyRect, _radioScrollY,
                _radioLog, _onlineFrontline?.Sectors, _onlineObjectives?.StaticTargets, _onlineObjectives?.DynamicTasks,
                _playerCoalition, _vp, in _palette);
            DrawScrollIndicator(_drawerBodyRect, _radioScrollY, _drawer.RadioOpsContentHeight);
        }
    }

    private void DrawCompactLegendPopover()
    {
        Color bg = NavigationChartRenderer.ToColor(_palette.BezelBackground);
        Color border = NavigationChartRenderer.ToColor(_palette.BezelBorder);
        Color rule = NavigationChartRenderer.ToColor(_palette.InnerRule);
        Color hdr = NavigationChartRenderer.ToColor(_palette.HeaderText);
        DrawRect(_popoverRect, bg);
        DrawRect(_popoverRect, border, filled: false, width: 1.5f);

        string title = TrOrFallback("navmap.btn.legend", "Pictogram Legend");
        DrawString(_font, new Vector2(_popoverRect.Position.X + 10.0f, _popoverRect.Position.Y + 19.0f),
            title.ToUpperInvariant(), HorizontalAlignment.Left, _popoverRect.Size.X - 20.0f, 11, hdr);
        DrawLine(new Vector2(_popoverRect.Position.X + 6.0f, _popoverRect.Position.Y + 26.0f),
            new Vector2(_popoverRect.End.X - 6.0f, _popoverRect.Position.Y + 26.0f), rule, 1.0f);

        bool onlineActive = _onlineBriefing is not null || _onlineFrontline is not null || _onlineGciAlerts is { Count: > 0 };
        _drawer.DrawLegendBody(this, _font, _drawerBodyRect, _legendScrollY, onlineActive, _renderer, in _palette);
        DrawScrollIndicator(_drawerBodyRect, _legendScrollY, _drawer.LegendContentHeight);
    }

    private void DrawScrollIndicator(Rect2 bodyRect, float scrollY, float contentHeight)
    {
        if (contentHeight <= bodyRect.Size.Y + 4.0f) return;
        float frac = Math.Clamp(bodyRect.Size.Y / contentHeight, 0.08f, 1.0f);
        float maxScroll = contentHeight - bodyRect.Size.Y;
        float t = maxScroll > 1.0f ? Math.Clamp(scrollY / maxScroll, 0.0f, 1.0f) : 0.0f;
        float barH = bodyRect.Size.Y * frac;
        float barY = bodyRect.Position.Y + (bodyRect.Size.Y - barH) * t;
        DrawRect(new Rect2(bodyRect.End.X - 5.0f, barY, 3.0f, barH), NavigationChartRenderer.ToColor(_palette.HeadingVector));
    }

    private string BuildBottomStatusTelemetry()
    {
        if (_pointerInside && _chartRect.HasPoint(_pointerLocal))
        {
            double u = (_pointerLocal.X - _chartRect.Position.X) / Math.Max(1.0, _chartRect.Size.X);
            double v = (_pointerLocal.Y - _chartRect.Position.Y) / Math.Max(1.0, _chartRect.Size.Y);
            double aspect = _chartRect.Size.X / Math.Max(1.0, _chartRect.Size.Y);
            double elev = _baker.TrySampleBakedElevation(u, v, out double eM) ? eM : double.NaN;
            NavCursorTelemetry c = _vp.EvaluateCursor(u, v, aspect, elev);

            string posStr = _vp.UseGlobeGeodetic
                ? string.Create(CultureInfo.InvariantCulture,
                    $"{Math.Abs(c.LatDeg):00.00}°{(c.LatDeg >= 0 ? 'N' : 'S')}  {Math.Abs(c.LonDeg):000.00}°{(c.LonDeg >= 0 ? 'E' : 'W')}")
                : string.Create(CultureInfo.InvariantCulture, $"E {c.EastM * 0.001:+0.0;-0.0} km  N {c.NorthM * 0.001:+0.0;-0.0} km");
            string elevStr = c.HasElevation
                ? string.Create(CultureInfo.InvariantCulture, $"  |  {TrOrFallback("navmap.cursor.elev", "Elev")} {c.ElevationM:0} m")
                : string.Empty;
            string eteStr = NavigationChartRenderer.FormatEte(c.EteSeconds);
            string etePart = eteStr.Length > 0 ? $" · ETE {eteStr}" : string.Empty;
            string fromLbl = TrOrFallback("navmap.cursor.from_you", "From you");

            return string.Create(CultureInfo.InvariantCulture,
                $"{posStr}{elevStr}  |  {fromLbl}: FLY {(int)Math.Round(c.BearingFromPlayerDeg) % 360:000}° ({c.ClockFromPlayer}h) · {c.DistanceFromPlayerKm:0.1} km{etePart}");
        }

        return TrOrFallback("navmap.hint_large", "LMB drag to pan · Wheel to zoom · Double-click to center · Hover any symbol for description · Esc to close");
    }

    private void DrawButton(Rect2 rect, string label, bool active, int fontSize = 11)
    {
        if (rect.Size.X <= 1.0f) return;
        bool hovered = _pointerInside && rect.HasPoint(_pointerLocal);
        Color hdrBg = NavigationChartRenderer.ToColor(_palette.HeaderBackground);
        Color ruleCol = NavigationChartRenderer.ToColor(_palette.InnerRule);
        Color accentCol = NavigationChartRenderer.ToColor(_palette.HeadingVector);
        Color bg = active
            ? new Color(accentCol.R, accentCol.G, accentCol.B, 0.42f)
            : (hovered
                ? new Color(MathF.Min(1.0f, hdrBg.R + 0.12f), MathF.Min(1.0f, hdrBg.G + 0.12f), MathF.Min(1.0f, hdrBg.B + 0.12f), 0.96f)
                : new Color(hdrBg.R, hdrBg.G, hdrBg.B, 0.92f));
        Color border = active || hovered ? accentCol : ruleCol;
        Color textCol = NavigationChartRenderer.ToColor(_palette.HeaderText);

        DrawRect(rect, bg);
        DrawRect(rect, border, filled: false, width: active ? 1.4f : 1.0f);
        float baseline = rect.Position.Y + (rect.Size.Y + fontSize * 0.72f) * 0.5f;
        DrawString(_font, new Vector2(rect.Position.X + 2.0f, baseline), label, HorizontalAlignment.Center, rect.Size.X - 4.0f, fontSize, textCol);
    }

    private static Rect2 AllocRightButton(ref float rightEdge, float y, float w, float h)
    {
        var r = new Rect2(rightEdge - w, y, w, h);
        rightEdge -= w + 5.0f;
        return r;
    }

    private static string TrOrFallback(string key, string fallback) =>
        LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : fallback;
}
