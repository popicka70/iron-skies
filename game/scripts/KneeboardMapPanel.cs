using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game;

/// <summary>
/// Custom Canvas2D 1944 pilot kneeboard &amp; tactical chart overlay.
/// Renders a clipped north-up parchment (day) / dark-slate red-illuminated (night)
/// navigation chart with range rings, oriented airfield runway bars, decluttered cities,
/// wind barb, and live tactical contacts with zero per-frame heap allocations.
/// </summary>
public sealed partial class KneeboardMapPanel : Control
{
    public const float PanelWidth = 356.0f;
    public const float PanelHeight = 436.0f;

    private const float ClipBarHeight = 5.0f;
    private const float HeaderTop = 6.0f;
    private const float HeaderHeight = 50.0f;
    private const float ChartMarginX = 12.0f;
    private const float ChartTop = 60.0f;
    private const float ChartSize = PanelWidth - ChartMarginX * 2.0f; // 332 x 332 px
    private const float FooterTop = ChartTop + ChartSize + 5.0f; // 397
    private const float FooterHeight = PanelHeight - FooterTop - 5.0f; // 34
    private const float RightMarginPx = 16.0f;
    private const float DefaultBottomMarginPx = 30.0f;

    private static readonly string[] HeadingStrings = BuildHeadingTable();
    private static readonly string[] SpeedKtStrings = BuildSpeedTable();
    private static readonly string[] AltFtStrings = BuildAltitudeTable();
    private static readonly string[] WindDirStrings = BuildWindDirTable();
    private static readonly string[] WindKtStrings = BuildWindKtTable();
    private static readonly string[] CountStrings = BuildCountTable();

    private static readonly Vector2[] ChevronPts = new Vector2[3];
    private static readonly Vector2[] DiamondPts = new Vector2[4];
    private static readonly Vector2[] PennantPts = new Vector2[3];
    private static readonly Vector2[] AircraftWingPts = new Vector2[4];

    private readonly KneeboardMapModel _model = new();
    private Font _font = null!;
    private string _aircraftName = "Aircraft";
    private bool _hasSnapshot;

    private float _cachedScale = -1.0f;
    private float _cachedBottomReserve = -1.0f;
    private Vector2 _cachedViewport = new(-1.0f, -1.0f);
    private string _cachedLanguage = string.Empty;
    private string _lblWindCalm = "WIND CALM";
    private string _lblCalm = "CALM";
    private string _lblFooterHint = "[M] MAP  [-/+] ZOOM";
    private string _lblFrd = "FRD";
    private string _lblBnd = "BND";
    private string _lblBmb = "BMB";
    private string _lblTgt = "TGT";
    private string _lblGciRadarLost = "RADAR LOST";
    private string _lblRecon = "RECON CONFIRMED";

    private IReadOnlyList<OnlineFrontlineSector>? _onlineSectors;
    private IReadOnlyList<OnlineStaticTargetStatus>? _onlineTargets;
    private IReadOnlyList<OnlineDynamicTaskSlot>? _onlineDynamicTasks;
    private IReadOnlyList<OnlineGciSectorAlert>? _onlineGciAlerts;
    private string _onlinePlayerCoalition = string.Empty;

    public KneeboardMapModel Model => _model;

    private void RefreshLocalizedLabelsIfNeeded()
    {
        string active = LocalizationService.CurrentLanguage;
        if (string.Equals(active, _cachedLanguage, StringComparison.Ordinal))
        {
            return;
        }

        _cachedLanguage = active;
        _lblWindCalm = LocalizationService.Tr("kneeboard.wind_calm");
        _lblCalm = LocalizationService.Tr("kneeboard.calm");
        _lblFooterHint = LocalizationService.Tr("kneeboard.footer_hint");
        _lblFrd = LocalizationService.Tr("kneeboard.legend.frd");
        _lblBnd = LocalizationService.Tr("kneeboard.legend.bnd");
        _lblBmb = LocalizationService.Tr("kneeboard.legend.bmb");
        _lblTgt = LocalizationService.Tr("kneeboard.legend.tgt");
        _lblGciRadarLost = LocalizationService.Tr("online.gci.radar_lost_badge");
        _lblRecon = LocalizationService.Tr("online.task.recon_revealed");
        RefreshOnlineLogisticsLabels();
    }

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        ClipContents = true;
        _font = ThemeDB.FallbackFont;
        Size = new Vector2(PanelWidth, PanelHeight);
        Visible = false;
    }

    public void Configure(
        string aircraftDisplayName,
        KneeboardAirfieldEntry[]? airfields,
        KneeboardCityEntry[]? cities)
    {
        _aircraftName = ShortenAircraftName(aircraftDisplayName);
        _model.SetCatalogs(airfields, cities);
    }

    public void SetZoomScale(KneeboardZoomScale scale)
    {
        _model.SetZoom(scale);
        if (_hasSnapshot)
        {
            QueueRedraw();
        }
    }

    public void SetZoomIndex(int index)
    {
        _model.SetZoomIndex(index);
        if (_hasSnapshot)
        {
            QueueRedraw();
        }
    }

    public bool ZoomIn()
    {
        bool changed = _model.ZoomIn();
        if (changed && _hasSnapshot)
        {
            QueueRedraw();
        }

        return changed;
    }

    public bool ZoomOut()
    {
        bool changed = _model.ZoomOut();
        if (changed && _hasSnapshot)
        {
            QueueRedraw();
        }

        return changed;
    }

    public void BeginEntities() => _model.BeginEntities();

    public void AddEntity(in KneeboardEntityInput entity) => _model.AddEntity(in entity);

    /// <summary>
    /// Supplies active Online Theatre Operations frontline sectors and static objectives
    /// drawn directly on the in-flight kneeboard chart (ADR-0063 / Spec 0127; zero HUD markers).
    /// </summary>
    public void SetOnlineOperationOverlay(
        OnlineFrontlinePacket? frontline,
        OnlineObjectivePacket? objectives,
        string? playerCoalition,
        IReadOnlyList<OnlineGciSectorAlert>? gciAlerts = null)
    {
        _onlineSectors = frontline?.Sectors;
        _onlineTargets = objectives?.StaticTargets;
        _onlineDynamicTasks = objectives?.DynamicTasks;
        if (gciAlerts is not null)
        {
            _onlineGciAlerts = gciAlerts;
        }

        _onlinePlayerCoalition = playerCoalition ?? string.Empty;
        if (_hasSnapshot)
        {
            QueueRedraw();
        }
    }

    public void SyncFrom(
        in KneeboardPlayerSnapshot player,
        float hudScale,
        Vector2 viewportSize,
        float bottomReservePx = 0.0f)
    {
        UpdatePlacement(hudScale, viewportSize, bottomReservePx);
        RefreshLocalizedLabelsIfNeeded();
        _model.Update(in player);
        _hasSnapshot = true;
        QueueRedraw();
    }

    public void RefreshPlacement(float hudScale, Vector2 viewportSize, float bottomReservePx = 0.0f)
    {
        UpdatePlacement(hudScale, viewportSize, bottomReservePx);
    }

    public override void _Draw()
    {
        if (!_hasSnapshot || _font is null)
        {
            return;
        }

        KneeboardPalette pal = _model.Palette;
        KneeboardPlayerSnapshot player = _model.Player;
        KneeboardZoomSpec zoom = _model.ActiveZoom;

        Color bezelBg = ToColor(pal.BezelBackground);
        Color bezelBorder = ToColor(pal.BezelBorder);
        Color innerRule = ToColor(pal.InnerRule);
        Color headerBg = ToColor(pal.HeaderBackground);
        Color headerText = ToColor(pal.HeaderText);
        Color headerSub = ToColor(pal.HeaderSubtext);
        Color headerAccent = ToColor(pal.HeaderAccent);
        Color chartBg = ToColor(pal.ChartBackground);
        Color gridCol = ToColor(pal.GridLine);
        Color ringCol = ToColor(pal.RangeRing);
        Color ringLabelCol = ToColor(pal.RangeRingLabel);
        Color cardinalCol = ToColor(pal.CardinalLabel);
        Color footerBg = ToColor(pal.FooterBackground);
        Color footerText = ToColor(pal.FooterText);

        // Clipboard outer body & border.
        DrawRect(new Rect2(0.0f, 3.0f, PanelWidth, PanelHeight - 3.0f), bezelBg);
        DrawRect(new Rect2(0.5f, 3.5f, PanelWidth - 1.0f, PanelHeight - 4.0f), bezelBorder, filled: false, width: 1.5f);

        // Top 1944 clipboard metal spring-clip tab.
        const float clipW = 104.0f;
        float clipX = (PanelWidth - clipW) * 0.5f;
        DrawRect(new Rect2(clipX, 0.0f, clipW, ClipBarHeight + 1.0f), bezelBorder);
        DrawRect(new Rect2(clipX + 4.0f, 1.5f, clipW - 8.0f, 2.0f), headerAccent);

        // Header bar.
        Rect2 headerRect = new(6.0f, HeaderTop, PanelWidth - 12.0f, HeaderHeight);
        DrawRect(headerRect, headerBg);
        DrawRect(new Rect2(6.5f, HeaderTop + 0.5f, PanelWidth - 13.0f, HeaderHeight - 1.0f), innerRule, filled: false, width: 1.0f);

        // Row 1: Aircraft title (left) + Scale pill badge (right).
        int titleFontSize = _aircraftName.Length > 24 ? 11 : 12;
        DrawString(
            _font,
            new Vector2(14.0f, HeaderTop + 18.0f),
            _aircraftName,
            HorizontalAlignment.Left,
            224.0f,
            titleFontSize,
            headerText);

        const float scalePillW = 98.0f;
        const float scalePillH = 18.0f;
        float scalePillX = PanelWidth - 14.0f - scalePillW;
        float scalePillY = HeaderTop + 5.0f;
        DrawRect(new Rect2(scalePillX, scalePillY, scalePillW, scalePillH), bezelBg);
        DrawRect(new Rect2(scalePillX + 0.5f, scalePillY + 0.5f, scalePillW - 1.0f, scalePillH - 1.0f), headerAccent, filled: false, width: 1.0f);
        DrawString(
            _font,
            new Vector2(scalePillX, scalePillY + 13.0f),
            zoom.ScaleLabel,
            HorizontalAlignment.Center,
            scalePillW,
            10,
            headerAccent);

        // Divider between header rows.
        DrawLine(
            new Vector2(12.0f, HeaderTop + 26.0f),
            new Vector2(PanelWidth - 12.0f, HeaderTop + 26.0f),
            innerRule,
            0.8f);

        // Row 2: HDG, Speed, Altitude, Wind (all from pre-cached tables, 0 B alloc).
        int hdgIdx = ((int)Math.Round(player.HeadingDeg)) % 360;
        if (hdgIdx < 0) hdgIdx += 360;
        int spdKt = Math.Clamp((int)Math.Round(player.SpeedMs * KneeboardMapModel.KnotsPerMs), 0, SpeedKtStrings.Length - 1);
        int altHundreds = Math.Clamp((int)Math.Round(player.AltitudeMslM * KneeboardMapModel.FeetPerMeter / 100.0), 0, AltFtStrings.Length - 1);

        float row2Y = HeaderTop + 42.0f;
        DrawString(_font, new Vector2(14.0f, row2Y), HeadingStrings[hdgIdx], HorizontalAlignment.Left, 78.0f, 11, headerAccent);
        DrawString(_font, new Vector2(90.0f, row2Y), SpeedKtStrings[spdKt], HorizontalAlignment.Left, 58.0f, 11, headerText);
        DrawString(_font, new Vector2(148.0f, row2Y), AltFtStrings[altHundreds], HorizontalAlignment.Left, 76.0f, 11, headerText);

        KneeboardWindBarb wind = _model.WindBarb;
        if (wind.IsCalm)
        {
            DrawString(_font, new Vector2(224.0f, row2Y), _lblWindCalm, HorizontalAlignment.Right, 118.0f, 10, headerSub);
        }
        else
        {
            int wDir = ((int)Math.Round(wind.FromHeadingDeg)) % 360;
            if (wDir < 0) wDir += 360;
            int wKt = Math.Clamp((int)Math.Round(wind.SpeedKnots), 0, WindKtStrings.Length - 1);
            DrawString(_font, new Vector2(226.0f, row2Y), "W", HorizontalAlignment.Left, 16.0f, 10, headerSub);
            DrawString(_font, new Vector2(241.0f, row2Y), WindDirStrings[wDir], HorizontalAlignment.Left, 44.0f, 10, headerText);
            DrawString(_font, new Vector2(280.0f, row2Y), WindKtStrings[wKt], HorizontalAlignment.Right, 62.0f, 10, headerSub);
        }

        // Chart canvas.
        Rect2 chartRect = new(ChartMarginX, ChartTop, ChartSize, ChartSize);
        DrawRect(chartRect, chartBg);

        // Cartographic world-anchored grid lines.
        ReadOnlySpan<double> vGrid = _model.VerticalGridUs;
        for (int i = 0; i < vGrid.Length; i++)
        {
            float gx = ChartMarginX + (float)vGrid[i] * ChartSize;
            DrawLine(new Vector2(gx, ChartTop + 1.0f), new Vector2(gx, ChartTop + ChartSize - 1.0f), gridCol, 1.0f);
        }

        ReadOnlySpan<double> hGrid = _model.HorizontalGridVs;
        for (int i = 0; i < hGrid.Length; i++)
        {
            float gy = ChartTop + (float)hGrid[i] * ChartSize;
            DrawLine(new Vector2(ChartMarginX + 1.0f, gy), new Vector2(ChartMarginX + ChartSize - 1.0f, gy), gridCol, 1.0f);
        }

        // Crosshair axes & concentric range rings.
        Vector2 center = new(ChartMarginX + ChartSize * 0.5f, ChartTop + ChartSize * 0.5f);
        DrawLine(new Vector2(ChartMarginX + 18.0f, center.Y), new Vector2(ChartMarginX + ChartSize - 18.0f, center.Y), gridCol, 0.9f);
        DrawLine(new Vector2(center.X, ChartTop + 18.0f), new Vector2(center.X, ChartTop + ChartSize - 18.0f), gridCol, 0.9f);

        float innerR = (float)_model.InnerRingRadiusUv * ChartSize;
        float outerR = (float)_model.OuterRingRadiusUv * ChartSize;
        DrawArc(center, innerR, 0.0f, Mathf.Tau, 64, ringCol, 1.1f, antialiased: true);
        DrawArc(center, outerR, 0.0f, Mathf.Tau, 72, ringCol, 1.2f, antialiased: true);

        // Range ring labels along 155° SSE radial (clear of N/E/S/W, wind barb, and Normandy/Channel airfields).
        const float ringSin = 0.42261826f;
        const float ringCosDown = 0.90630779f;
        Color ringPillBg = chartBg;
        ringPillBg.A = 0.80f;
        float inLblX = center.X + innerR * ringSin - 17.0f;
        float inLblY = center.Y + innerR * ringCosDown + 4.0f;
        DrawRect(new Rect2(inLblX + 2.0f, inLblY - 9.0f, 30.0f, 11.0f), ringPillBg);
        DrawString(
            _font,
            new Vector2(inLblX, inLblY),
            zoom.InnerRingLabel,
            HorizontalAlignment.Center,
            34.0f,
            9,
            ringLabelCol);

        float outLblX = center.X + outerR * ringSin - 19.0f;
        float outLblY = center.Y + outerR * ringCosDown + 4.0f;
        DrawRect(new Rect2(outLblX + 2.0f, outLblY - 9.0f, 34.0f, 11.0f), ringPillBg);
        DrawString(
            _font,
            new Vector2(outLblX, outLblY),
            zoom.OuterRingLabel,
            HorizontalAlignment.Center,
            38.0f,
            9,
            ringLabelCol);

        // Cities (under airfields and contacts so runways and aircraft stay legible).
        DrawCities(in pal);

        // Online Theatre Operations frontline sectors, coarse GCI sector alerts, and dynamic task zones.
        DrawOnlineSectors(in pal);
        DrawOnlineGciAndTasks(in pal);
        DrawOnlineLogisticsOverlay(in pal, beforeAirfields: true);

        // Airfields with oriented runway bars.
        DrawAirfields(in pal);
        DrawOnlineLogisticsOverlay(in pal, beforeAirfields: false);

        // Live tactical entities (strike targets, bombers, friendlies, bandits).
        DrawEntities(in pal);

        // Online Theatre Operations static objective markers.
        DrawOnlineTargets(in pal);

        // Player heading vector and ownship silhouette on top.
        DrawPlayer(center, outerR, player.HeadingDeg, in pal);

        // Wind barb badge (top-right inside chart).
        DrawWindBarbWidget(in wind, in pal);

        // Cardinal tick labels & double cartographic frame.
        DrawCardinalsAndFrame(chartRect, center, cardinalCol, innerRule);

        // Footer bar: tactical legend & key hints.
        DrawFooter(footerBg, innerRule, footerText, in pal);
    }

    private void DrawCities(in KneeboardPalette pal)
    {
        Color dotCol = ToColor(pal.CityDot);
        Color labelCol = ToColor(pal.CityLabel);
        Color casingCol = ToColor(pal.ChartBackground);
        casingCol.A = 0.72f;

        ReadOnlySpan<KneeboardProjectedCity> cities = _model.VisibleCities;
        for (int i = 0; i < cities.Length; i++)
        {
            ref readonly KneeboardProjectedCity c = ref cities[i];
            Vector2 p = new(ChartMarginX + (float)c.U * ChartSize, ChartTop + (float)c.V * ChartSize);
            float outerR = c.IsCapital ? 4.0f : 3.0f;
            DrawCircle(p, outerR, casingCol);
            DrawArc(p, outerR, 0.0f, Mathf.Tau, 16, dotCol, c.IsCapital ? 1.5f : 1.1f, antialiased: true);
            DrawCircle(p, c.IsCapital ? 1.8f : 1.2f, dotCol);

            DrawAnchoredLabel(p, c.Label, c.LabelAlignX, c.LabelAlignY, 6.0f, c.IsCapital ? 10 : 9, labelCol, casingCol);
        }
    }

    private void DrawAirfields(in KneeboardPalette pal)
    {
        Color runwayCol = ToColor(pal.AirfieldRunway);
        Color casingCol = ToColor(pal.AirfieldRunwayCasing);
        Color labelCol = ToColor(pal.AirfieldLabel);
        Color textBackdrop = ToColor(pal.ChartBackground);
        textBackdrop.A = 0.78f;

        ReadOnlySpan<KneeboardProjectedAirfield> airfields = _model.VisibleAirfields;
        for (int i = 0; i < airfields.Length; i++)
        {
            ref readonly KneeboardProjectedAirfield af = ref airfields[i];
            Vector2 p = new(ChartMarginX + (float)af.U * ChartSize, ChartTop + (float)af.V * ChartSize);
            Vector2 half = new((float)af.RunwayHalfU * ChartSize, (float)af.RunwayHalfV * ChartSize);
            Vector2 a = p - half;
            Vector2 b = p + half;

            // Subtle aerodrome circle + crisp oriented runway bar with high-contrast casing.
            float len = half.Length();
            DrawArc(p, MathF.Max(len + 2.5f, 6.5f), 0.0f, Mathf.Tau, 20, runwayCol * new Color(1, 1, 1, 0.35f), 1.0f, antialiased: true);
            DrawLine(a, b, casingCol, 5.2f, antialiased: true);
            DrawLine(a, b, runwayCol, 2.8f, antialiased: true);

            // Tiny perpendicular threshold ticks at both runway ends.
            if (len > 1.0f)
            {
                Vector2 perp = new(-half.Y / len * 2.6f, half.X / len * 2.6f);
                DrawLine(a - perp, a + perp, runwayCol, 1.4f, antialiased: true);
                DrawLine(b - perp, b + perp, runwayCol, 1.4f, antialiased: true);
            }

            if (af.ShowLabel)
            {
                DrawAnchoredLabel(p, af.Label, af.LabelAlignX, af.LabelAlignY, MathF.Max(len + 3.0f, 8.0f), 10, labelCol, textBackdrop);
            }
        }
    }

    private void DrawEntities(in KneeboardPalette pal)
    {
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color bomberCol = ToColor(pal.BomberColor);
        Color strikeCol = ToColor(pal.StrikeTargetColor);
        Color outlineCol = ToColor(pal.PlayerOutline);
        Vector2 center = new(ChartMarginX + ChartSize * 0.5f, ChartTop + ChartSize * 0.5f);

        int wingmanSlot = 0;
        int bomberSlot = 0;
        int enemySlot = 0;

        ReadOnlySpan<KneeboardProjectedEntity> entities = _model.VisibleEntities;
        for (int i = 0; i < entities.Length; i++)
        {
            ref readonly KneeboardProjectedEntity e = ref entities[i];
            Vector2 p = new(ChartMarginX + (float)e.U * ChartSize, ChartTop + (float)e.V * ChartSize);

            // On wide Sector/Continental scales, keep close-in tactical contacts readable around
            // the ownship silhouette while preserving their true bearing from the player.
            Vector2 delta = p - center;
            float distPx = delta.Length();
            if (e.Kind == KneeboardEntityKind.FriendlyWingman)
            {
                if (distPx < 17.0f)
                {
                    Vector2 dir = distPx > 0.4f
                        ? delta / distPx
                        : (wingmanSlot % 2 == 0 ? new Vector2(-0.85f, 0.52f) : new Vector2(0.85f, 0.52f));
                    p = center + dir * 17.0f;
                }

                wingmanSlot++;
                DrawOrientedChevron(p, e.HeadingDeg, 5.5f, friendlyCol, outlineCol);
            }
            else if (e.Kind == KneeboardEntityKind.Bomber)
            {
                if (distPx < 28.0f)
                {
                    Vector2 dir = distPx > 0.4f ? delta / distPx : new Vector2(0.0f, -1.0f);
                    Vector2 side = new(-dir.Y, dir.X);
                    float fan = (bomberSlot - 1) * 11.0f;
                    float depth = bomberSlot == 1 ? 32.0f : 26.0f;
                    p = center + dir * depth + side * fan;
                }

                bomberSlot++;
                DrawBomberDiamond(p, e.HeadingDeg, bomberCol, outlineCol);
            }
            else if (e.Kind == KneeboardEntityKind.EnemyFighter)
            {
                if (distPx < 23.0f)
                {
                    Vector2 dir = distPx > 0.4f ? delta / distPx : new Vector2(0.45f, -0.89f);
                    Vector2 side = new(-dir.Y, dir.X);
                    float fan = enemySlot == 0 ? 12.0f : -12.0f;
                    p = center + dir * 23.0f + side * fan;
                }

                enemySlot++;
                DrawOrientedChevron(p, e.HeadingDeg, 6.0f, enemyCol, outlineCol);
            }
            else
            {
                DrawStrikeTargetMarker(p, strikeCol, outlineCol);
            }
        }
    }

    private void DrawStrikeTargetMarker(Vector2 p, Color color, Color outline)
    {
        const float r = 5.0f;
        DrawArc(p, r + 2.0f, 0.0f, Mathf.Tau, 16, outline, 2.2f, antialiased: true);
        DrawArc(p, r + 2.0f, 0.0f, Mathf.Tau, 16, color, 1.2f, antialiased: true);
        DrawLine(p + new Vector2(-r, -r), p + new Vector2(r, r), outline, 3.2f, antialiased: true);
        DrawLine(p + new Vector2(-r, r), p + new Vector2(r, -r), outline, 3.2f, antialiased: true);
        DrawLine(p + new Vector2(-r, -r), p + new Vector2(r, r), color, 1.8f, antialiased: true);
        DrawLine(p + new Vector2(-r, r), p + new Vector2(r, -r), color, 1.8f, antialiased: true);
    }

    private void DrawBomberDiamond(Vector2 p, double headingDeg, Color color, Color outline)
    {
        const float r = 4.8f;
        DiamondPts[0] = p + new Vector2(0.0f, -r - 1.0f);
        DiamondPts[1] = p + new Vector2(r + 1.0f, 0.0f);
        DiamondPts[2] = p + new Vector2(0.0f, r + 1.0f);
        DiamondPts[3] = p + new Vector2(-r - 1.0f, 0.0f);
        DrawColoredPolygon(DiamondPts, outline);

        DiamondPts[0] = p + new Vector2(0.0f, -r);
        DiamondPts[1] = p + new Vector2(r, 0.0f);
        DiamondPts[2] = p + new Vector2(0.0f, r);
        DiamondPts[3] = p + new Vector2(-r, 0.0f);
        DrawColoredPolygon(DiamondPts, color);

        // Short nose heading tick.
        double rad = headingDeg * DeterministicMath.DegToRad;
        Vector2 dir = new((float)DeterministicMath.Sin(rad), (float)-DeterministicMath.Cos(rad));
        DrawLine(p + dir * r, p + dir * (r + 4.5f), color, 1.5f, antialiased: true);
    }

    private void DrawOrientedChevron(Vector2 p, double headingDeg, float size, Color color, Color outline)
    {
        double rad = headingDeg * DeterministicMath.DegToRad;
        Vector2 fwd = new((float)DeterministicMath.Sin(rad), (float)-DeterministicMath.Cos(rad));
        Vector2 right = new(-fwd.Y, fwd.X);

        float outerSize = size + 1.1f;
        ChevronPts[0] = p + fwd * outerSize;
        ChevronPts[1] = p - fwd * (outerSize * 0.72f) + right * (outerSize * 0.78f);
        ChevronPts[2] = p - fwd * (outerSize * 0.72f) - right * (outerSize * 0.78f);
        DrawColoredPolygon(ChevronPts, outline);

        ChevronPts[0] = p + fwd * size;
        ChevronPts[1] = p - fwd * (size * 0.70f) + right * (size * 0.74f);
        ChevronPts[2] = p - fwd * (size * 0.70f) - right * (size * 0.74f);
        DrawColoredPolygon(ChevronPts, color);
    }

    private void DrawPlayer(Vector2 center, float outerRingRadius, double headingDeg, in KneeboardPalette pal)
    {
        Color symCol = ToColor(pal.PlayerSymbol);
        Color outCol = ToColor(pal.PlayerOutline);
        Color vecCol = ToColor(pal.HeadingVector);

        double rad = headingDeg * DeterministicMath.DegToRad;
        Vector2 fwd = new((float)DeterministicMath.Sin(rad), (float)-DeterministicMath.Cos(rad));
        Vector2 right = new(-fwd.Y, fwd.X);

        // Dashed heading vector out to the outer range ring.
        float startD = 12.0f;
        float endD = MathF.Min(outerRingRadius, ChartSize * 0.42f);
        const float dashLen = 7.0f;
        const float gapLen = 5.0f;
        for (float d = startD; d < endD; d += dashLen + gapLen)
        {
            float d2 = MathF.Min(d + dashLen, endD);
            DrawLine(center + fwd * d, center + fwd * d2, vecCol, 1.5f, antialiased: true);
        }

        // Miniature WW2 fighter silhouette (fuselage + main wing + tailplane) with high-contrast casing.
        Vector2 nose = center + fwd * 9.5f;
        Vector2 tail = center - fwd * 8.0f;
        Vector2 wingCenter = center + fwd * 1.2f;
        Vector2 wingL = wingCenter - right * 9.5f - fwd * 1.2f;
        Vector2 wingR = wingCenter + right * 9.5f - fwd * 1.2f;
        Vector2 tailCenter = center - fwd * 6.2f;
        Vector2 tailL = tailCenter - right * 4.2f;
        Vector2 tailR = tailCenter + right * 4.2f;

        // Outer casing
        DrawLine(tail, nose, outCol, 4.4f, antialiased: true);
        DrawLine(wingL, wingR, outCol, 4.4f, antialiased: true);
        DrawLine(tailL, tailR, outCol, 3.4f, antialiased: true);

        // Inner aircraft ink
        DrawLine(tail, nose, symCol, 2.2f, antialiased: true);
        AircraftWingPts[0] = wingCenter + fwd * 1.4f;
        AircraftWingPts[1] = wingR;
        AircraftWingPts[2] = wingCenter - fwd * 1.8f;
        AircraftWingPts[3] = wingL;
        DrawColoredPolygon(AircraftWingPts, symCol);
        DrawLine(tailL, tailR, symCol, 1.8f, antialiased: true);
    }

    private void DrawOnlineSectors(in KneeboardPalette pal)
    {
        if (_onlineSectors is null || _onlineSectors.Count == 0)
        {
            return;
        }

        KneeboardPlayerSnapshot player = _model.Player;
        if (!player.UseGlobeGeodetic)
        {
            return;
        }

        double halfExtentM = _model.ActiveZoom.HalfExtentMeters;
        double cosLat = Math.Clamp(Math.Cos(player.LatDeg * DeterministicMath.DegToRad), 0.25, 1.0);
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color contestedCol = ToColor(pal.BomberColor);

        for (int i = 0; i < _onlineSectors.Count; i++)
        {
            OnlineFrontlineSector s = _onlineSectors[i];
            if (!TryProjectOnlineGeo(s.Lat, s.Lon, in player, halfExtentM, cosLat, out Vector2 p, marginPx: 48.0f))
            {
                continue;
            }

            bool isFriendly = _onlinePlayerCoalition.Length > 0
                && string.Equals(s.OwnerCoalition, _onlinePlayerCoalition, StringComparison.OrdinalIgnoreCase);
            Color baseCol = string.IsNullOrEmpty(s.OwnerCoalition)
                ? contestedCol
                : (isFriendly ? friendlyCol : enemyCol);
            float radiusPx = Math.Clamp((float)(s.RadiusKm * 1000.0 / (halfExtentM * 2.0) * ChartSize), 8.0f, ChartSize * 0.48f);
            DrawCircle(p, radiusPx, new Color(baseCol.R, baseCol.G, baseCol.B, 0.11f));
            DrawArc(p, radiusPx, 0.0f, Mathf.Tau, 36, new Color(baseCol.R, baseCol.G, baseCol.B, 0.52f), 1.3f, antialiased: true);
            if (s.Contested)
            {
                DrawArc(p, radiusPx + 2.5f, 0.0f, Mathf.Tau, 36, new Color(contestedCol.R, contestedCol.G, contestedCol.B, 0.78f), 1.4f, antialiased: true);
            }
        }
    }

    private void DrawOnlineGciAndTasks(in KneeboardPalette pal)
    {
        KneeboardPlayerSnapshot player = _model.Player;
        if (!player.UseGlobeGeodetic) return;
        double halfExtentM = _model.ActiveZoom.HalfExtentMeters;
        double cosLat = Math.Clamp(Math.Cos(player.LatDeg * DeterministicMath.DegToRad), 0.25, 1.0);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color bomberCol = ToColor(pal.BomberColor);
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color backdrop = ToColor(pal.ChartBackground);
        backdrop.A = 0.80f;

        if (_onlineGciAlerts is { Count: > 0 })
        {
            float pulse = 0.72f + 0.28f * MathF.Sin((float)(Time.GetTicksMsec() * 0.005));
            for (int i = 0; i < _onlineGciAlerts.Count; i++)
            {
                OnlineGciSectorAlert a = _onlineGciAlerts[i];
                float alpha = (float)a.Intensity01;
                if (alpha <= 0.02f || !TryProjectOnlineGeo(a.SectorLat, a.SectorLon, in player, halfExtentM, cosLat, out Vector2 p, 56.0f)) continue;
                float r = Math.Clamp((float)(a.SectorRadiusKm * 1000.0 / (halfExtentM * 2.0) * ChartSize), 14.0f, ChartSize * 0.44f);
                bool radarLost = a.Kind == OnlineGciCalloutKind.RadarLost;
                Color col = radarLost ? enemyCol : bomberCol;
                DrawCircle(p, r, new Color(col.R, col.G, col.B, (radarLost ? 0.16f : 0.09f) * alpha));
                DrawDashedKneeboardCircle(p, r + 2.0f, new Color(col.R, col.G, col.B, 0.88f * alpha * pulse), 1.8f, 18);
                string lbl = radarLost
                    ? _lblGciRadarLost
                    : (a.Kind == OnlineGciCalloutKind.TaskAssigned
                        ? LocalizationService.Tr("online.gci.legend_alert")
                        : (a.AltitudeAngels > 0
                            ? LocalizationService.Tr("online.gci.sector_alert", string.Create(CultureInfo.InvariantCulture, $"{a.BearingDeg:000}"), a.AltitudeAngels)
                            : string.Create(CultureInfo.InvariantCulture, $"{LocalizationService.Tr("online.gci.legend_alert")} {a.BearingDeg:000}°")));
                DrawAnchoredLabel(p, lbl, 1, -1, MathF.Min(r * 0.45f, 14.0f), 9, new Color(col.R, col.G, col.B, MathF.Min(1.0f, alpha * 1.25f)), backdrop);
            }
        }

        if (_onlineDynamicTasks is { Count: > 0 })
        {
            Color reconCol = new(0.28f, 0.86f, 0.74f, 1.0f);
            for (int i = 0; i < _onlineDynamicTasks.Count; i++)
            {
                OnlineDynamicTaskSlot t = _onlineDynamicTasks[i];
                if (((OnlineTaskStatus)t.Status != OnlineTaskStatus.Active && !t.RevealedByRecon)
                    || !TryProjectOnlineGeo(t.Lat, t.Lon, in player, halfExtentM, cosLat, out Vector2 p, 42.0f)) continue;
                float r = Math.Clamp((float)(Math.Max(500.0, t.RadiusM) / (halfExtentM * 2.0) * ChartSize), 8.0f, ChartSize * 0.36f);
                Color col = t.RevealedByRecon ? reconCol : ((OnlineTaskKind)t.Kind == OnlineTaskKind.AerialRecon ? bomberCol : friendlyCol);
                DrawDashedKneeboardCircle(p, r, new Color(col.R, col.G, col.B, 0.82f), t.RevealedByRecon ? 1.6f : 1.2f, 16);
                if (t.RevealedByRecon)
                {
                    DrawArc(p, 4.5f, 0.0f, Mathf.Tau, 14, reconCol, 1.4f, antialiased: true);
                    DrawAnchoredLabel(p, _lblRecon, 1, 1, 7.0f, 8, reconCol, backdrop);
                }
            }
        }
    }

    private void DrawDashedKneeboardCircle(Vector2 c, float r, Color col, float w, int segs)
    {
        float step = Mathf.Tau / segs;
        for (int i = 0; i < segs; i += 2) DrawArc(c, r, i * step, (i + 1) * step, 4, col, w, antialiased: true);
    }

    private void DrawOnlineTargets(in KneeboardPalette pal)
    {
        if (_onlineTargets is null || _onlineTargets.Count == 0)
        {
            return;
        }

        KneeboardPlayerSnapshot player = _model.Player;
        if (!player.UseGlobeGeodetic)
        {
            return;
        }

        double halfExtentM = _model.ActiveZoom.HalfExtentMeters;
        double cosLat = Math.Clamp(Math.Cos(player.LatDeg * DeterministicMath.DegToRad), 0.25, 1.0);
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.StrikeTargetColor);
        Color outlineCol = ToColor(pal.PlayerOutline);
        Color dimCol = ToColor(pal.CityDot);

        for (int i = 0; i < _onlineTargets.Count; i++)
        {
            OnlineStaticTargetStatus t = _onlineTargets[i];
            if (!TryProjectOnlineGeo(t.Lat, t.Lon, in player, halfExtentM, cosLat, out Vector2 p, marginPx: -4.0f))
            {
                continue;
            }

            if (t.Destroyed)
            {
                DrawLine(p + new Vector2(-3.5f, -3.5f), p + new Vector2(3.5f, 3.5f), dimCol, 1.4f, antialiased: true);
                DrawLine(p + new Vector2(-3.5f, 3.5f), p + new Vector2(3.5f, -3.5f), dimCol, 1.4f, antialiased: true);
                continue;
            }

            bool isFriendly = _onlinePlayerCoalition.Length > 0
                && string.Equals(t.OwnerCoalition, _onlinePlayerCoalition, StringComparison.OrdinalIgnoreCase);
            Color col = isFriendly ? friendlyCol : enemyCol;
            DrawStrikeTargetMarker(p, col, outlineCol);
            float frac = t.HealthPercent / 100.0f;
            DrawRect(new Rect2(p.X - 6.0f, p.Y + 6.5f, 12.0f, 2.5f), outlineCol);
            DrawRect(new Rect2(p.X - 6.0f, p.Y + 6.5f, 12.0f * frac, 2.5f), col);
        }
    }

    private static bool TryProjectOnlineGeo(
        double latDeg,
        double lonDeg,
        in KneeboardPlayerSnapshot player,
        double halfExtentM,
        double cosLat,
        out Vector2 screenPos,
        float marginPx)
    {
        const double metersPerDegLat = 111_132.92;
        double dNorthM = (latDeg - player.LatDeg) * metersPerDegLat;
        double dEastM = (lonDeg - player.LonDeg) * metersPerDegLat * cosLat;
        double u = 0.5 + dEastM / (2.0 * halfExtentM);
        double v = 0.5 - dNorthM / (2.0 * halfExtentM);
        float px = ChartMarginX + (float)u * ChartSize;
        float py = ChartTop + (float)v * ChartSize;
        screenPos = new Vector2(px, py);
        return px >= ChartMarginX - marginPx && px <= ChartMarginX + ChartSize + marginPx
            && py >= ChartTop - marginPx && py <= ChartTop + ChartSize + marginPx;
    }

    private void DrawWindBarbWidget(in KneeboardWindBarb wind, in KneeboardPalette pal)
    {
        const float boxW = 54.0f;
        const float boxH = 54.0f;
        float x = ChartMarginX + ChartSize - boxW - 6.0f;
        float y = ChartTop + 6.0f;

        Color boxBg = ToColor(pal.ChartBackground);
        boxBg.A = 0.86f;
        Color rule = ToColor(pal.InnerRule);
        Color barbCol = ToColor(pal.WindBarb);
        Color txtCol = ToColor(pal.WindText);

        DrawRect(new Rect2(x, y, boxW, boxH), boxBg);
        DrawRect(new Rect2(x + 0.5f, y + 0.5f, boxW - 1.0f, boxH - 1.0f), rule, filled: false, width: 0.9f);

        Vector2 origin = new(x + boxW * 0.5f, y + 22.0f);
        if (wind.IsCalm)
        {
            DrawArc(origin, 6.0f, 0.0f, Mathf.Tau, 20, barbCol, 1.2f, antialiased: true);
            DrawCircle(origin, 2.2f, barbCol);
            DrawString(_font, new Vector2(x, y + boxH - 5.0f), _lblCalm, HorizontalAlignment.Center, boxW, 9, txtCol);
            return;
        }

        // Standard meteorological wind barb: shaft extends toward wind-FROM direction.
        Vector2 dir = new((float)wind.ShaftDirX, (float)wind.ShaftDirY);
        // Feathers point to the left of the wind vector (clockwise +90° from shaft-toward-from).
        Vector2 featherDir = new(-dir.Y, dir.X);
        const float shaftLen = 17.0f;
        Vector2 tip = origin + dir * shaftLen;

        DrawCircle(origin, 2.2f, barbCol);
        DrawLine(origin, tip, barbCol, 1.6f, antialiased: true);

        float cursor = shaftLen;
        for (int p = 0; p < wind.PennantCount && cursor > 5.0f; p++)
        {
            Vector2 p1 = origin + dir * cursor;
            Vector2 p2 = origin + dir * (cursor - 4.5f);
            Vector2 apex = p1 + featherDir * 7.0f;
            PennantPts[0] = p1;
            PennantPts[1] = p2;
            PennantPts[2] = apex;
            DrawColoredPolygon(PennantPts, barbCol);
            cursor -= 5.8f;
        }

        for (int f = 0; f < wind.FullFeatherCount && cursor > 4.0f; f++)
        {
            Vector2 b = origin + dir * cursor;
            Vector2 e = b + featherDir * 7.2f + dir * 2.0f;
            DrawLine(b, e, barbCol, 1.4f, antialiased: true);
            cursor -= 3.6f;
        }

        if (wind.HalfFeatherCount > 0 && cursor > 3.0f)
        {
            float halfPos = (wind.PennantCount == 0 && wind.FullFeatherCount == 0)
                ? shaftLen - 3.5f
                : cursor;
            Vector2 b = origin + dir * halfPos;
            Vector2 e = b + featherDir * 4.0f + dir * 1.1f;
            DrawLine(b, e, barbCol, 1.4f, antialiased: true);
        }

        int wKt = Math.Clamp((int)Math.Round(wind.SpeedKnots), 0, WindKtStrings.Length - 1);
        DrawString(_font, new Vector2(x, y + boxH - 5.0f), WindKtStrings[wKt], HorizontalAlignment.Center, boxW, 9, txtCol);
    }

    private void DrawCardinalsAndFrame(Rect2 chartRect, Vector2 center, Color cardinalCol, Color frameCol)
    {
        // Outer and inner cartographic frame lines.
        DrawRect(
            new Rect2(chartRect.Position.X + 0.5f, chartRect.Position.Y + 0.5f, chartRect.Size.X - 1.0f, chartRect.Size.Y - 1.0f),
            frameCol,
            filled: false,
            width: 1.4f);
        DrawRect(
            new Rect2(chartRect.Position.X + 3.5f, chartRect.Position.Y + 3.5f, chartRect.Size.X - 7.0f, chartRect.Size.Y - 7.0f),
            frameCol * new Color(1, 1, 1, 0.55f),
            filled: false,
            width: 0.8f);

        // N / E / S / W labels with subtle north tick.
        DrawString(_font, new Vector2(center.X - 12.0f, ChartTop + 15.0f), "N", HorizontalAlignment.Center, 24.0f, 11, cardinalCol);
        DrawString(_font, new Vector2(center.X - 12.0f, ChartTop + ChartSize - 6.0f), "S", HorizontalAlignment.Center, 24.0f, 11, cardinalCol);
        DrawString(_font, new Vector2(ChartMarginX + ChartSize - 16.0f, center.Y + 4.0f), "E", HorizontalAlignment.Center, 14.0f, 11, cardinalCol);
        DrawString(_font, new Vector2(ChartMarginX + 4.0f, center.Y + 4.0f), "W", HorizontalAlignment.Center, 14.0f, 11, cardinalCol);
    }

    private void DrawFooter(Color footerBg, Color ruleCol, Color textCol, in KneeboardPalette pal)
    {
        Rect2 footerRect = new(6.0f, FooterTop, PanelWidth - 12.0f, FooterHeight);
        DrawRect(footerRect, footerBg);
        DrawRect(new Rect2(6.5f, FooterTop + 0.5f, PanelWidth - 13.0f, FooterHeight - 1.0f), ruleCol, filled: false, width: 1.0f);

        float midY = FooterTop + 17.0f;
        float textY = FooterTop + 21.0f;
        float x = 14.0f;

        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color bomberCol = ToColor(pal.BomberColor);
        Color strikeCol = ToColor(pal.StrikeTargetColor);

        // Compact color-coded legend / live contact counts.
        x = DrawLegendCounter(x, midY, textY, friendlyCol, _lblFrd, _model.FriendlyCount, textCol);
        x = DrawLegendCounter(x, midY, textY, enemyCol, _lblBnd, _model.EnemyCount, textCol);
        if (_model.BomberCount > 0 || _model.StrikeTargetCount == 0)
        {
            x = DrawLegendCounter(x, midY, textY, bomberCol, _lblBmb, _model.BomberCount, textCol);
        }

        if (_model.StrikeTargetCount > 0)
        {
            DrawLegendCounter(x, midY, textY, strikeCol, _lblTgt, _model.StrikeTargetCount, textCol);
        }

        DrawString(
            _font,
            new Vector2(PanelWidth - 132.0f, textY),
            _lblFooterHint,
            HorizontalAlignment.Right,
            118.0f,
            9,
            textCol);
    }

    private float DrawLegendCounter(
        float x,
        float iconY,
        float textY,
        Color dotColor,
        string code,
        int count,
        Color textColor)
    {
        DrawCircle(new Vector2(x + 4.0f, iconY), 3.4f, dotColor);
        DrawString(_font, new Vector2(x + 10.0f, textY), code, HorizontalAlignment.Left, 28.0f, 9, textColor);
        int clamped = Math.Clamp(count, 0, CountStrings.Length - 1);
        DrawString(_font, new Vector2(x + 34.0f, textY), CountStrings[clamped], HorizontalAlignment.Left, 18.0f, 9, dotColor);
        return x + 52.0f;
    }

    private void DrawAnchoredLabel(
        Vector2 anchor,
        string text,
        sbyte alignX,
        sbyte alignY,
        float offsetPx,
        int fontSize,
        Color textCol,
        Color backdropCol)
    {
        if (string.IsNullOrEmpty(text))
        {
            return;
        }

        const float maxW = 132.0f;
        float approxW = MathF.Min(maxW, text.Length * (fontSize * 0.58f) + 6.0f);
        float x = alignX > 0
            ? anchor.X + offsetPx
            : anchor.X - offsetPx - approxW;
        float baselineY = alignY > 0
            ? anchor.Y + offsetPx + fontSize * 0.45f
            : anchor.Y - offsetPx + 2.0f;

        // Clamp strictly inside chart interior so text never clips border.
        float minX = ChartMarginX + 6.0f;
        float maxX = ChartMarginX + ChartSize - approxW - 6.0f;
        x = Mathf.Clamp(x, minX, MathF.Max(minX, maxX));
        baselineY = Mathf.Clamp(baselineY, ChartTop + 18.0f, ChartTop + ChartSize - 10.0f);

        // Subtle chart-tinted pill behind label so text stays sharp across grid lines & rings.
        DrawRect(new Rect2(x - 2.0f, baselineY - fontSize, approxW + 4.0f, fontSize + 3.0f), backdropCol);
        DrawString(
            _font,
            new Vector2(x, baselineY),
            text,
            alignX > 0 ? HorizontalAlignment.Left : HorizontalAlignment.Right,
            approxW,
            fontSize,
            textCol);
    }

    private void UpdatePlacement(float hudScale, Vector2 viewportSize, float bottomReservePx)
    {
        float s = Mathf.Clamp(hudScale, 0.8f, 1.35f);
        float effectiveBottom = Mathf.Max(DefaultBottomMarginPx, bottomReservePx);
        float availH = MathF.Max(260.0f, viewportSize.Y - effectiveBottom - 20.0f);
        if (PanelHeight * s > availH)
        {
            s = Mathf.Clamp(availH / PanelHeight, 0.65f, s);
        }

        if (Mathf.Abs(s - _cachedScale) < 0.001f
            && Mathf.Abs(effectiveBottom - _cachedBottomReserve) < 0.5f
            && _cachedViewport == viewportSize)
        {
            return;
        }

        _cachedScale = s;
        _cachedBottomReserve = effectiveBottom;
        _cachedViewport = viewportSize;

        Scale = new Vector2(s, s);
        Position = new Vector2(
            Mathf.Max(12.0f, viewportSize.X - PanelWidth * s - RightMarginPx),
            Mathf.Max(14.0f, viewportSize.Y - PanelHeight * s - effectiveBottom));
    }

    private static Color ToColor(in KneeboardRgba c) => new(c.R, c.G, c.B, c.A);

    private static string ShortenAircraftName(string? displayName)
    {
        if (string.IsNullOrWhiteSpace(displayName))
        {
            return "Aircraft";
        }

        string s = displayName.Trim();
        if (s.Length > 32)
        {
            s = s.Substring(0, 31).TrimEnd() + ".";
        }

        return s;
    }

    private static string[] BuildHeadingTable()
    {
        var table = new string[360];
        for (int i = 0; i < 360; i++)
        {
            table[i] = string.Create(CultureInfo.InvariantCulture, $"HDG {i:000}°");
        }

        return table;
    }

    private static string[] BuildSpeedTable()
    {
        var table = new string[601];
        for (int i = 0; i < table.Length; i++)
        {
            table[i] = string.Create(CultureInfo.InvariantCulture, $"{i} kt");
        }

        return table;
    }

    private static string[] BuildAltitudeTable()
    {
        var table = new string[501];
        for (int i = 0; i < table.Length; i++)
        {
            int ft = i * 100;
            table[i] = string.Create(CultureInfo.InvariantCulture, $"{ft:N0} ft");
        }

        return table;
    }

    private static string[] BuildWindDirTable()
    {
        var table = new string[360];
        for (int i = 0; i < 360; i++)
        {
            table[i] = string.Create(CultureInfo.InvariantCulture, $"{i:000}°");
        }

        return table;
    }

    private static string[] BuildWindKtTable()
    {
        var table = new string[151];
        for (int i = 0; i < table.Length; i++)
        {
            table[i] = string.Create(CultureInfo.InvariantCulture, $"{i} kt");
        }

        return table;
    }

    private static string[] BuildCountTable()
    {
        var table = new string[65];
        for (int i = 0; i < table.Length; i++)
        {
            table[i] = i.ToString(CultureInfo.InvariantCulture);
        }

        return table;
    }
}
