using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.UI;

namespace IronSkies.Game;

/// <summary>Interactive 2D tactical theatre canvas drawing coastlines, sectors, targets, and clickable airfields.</summary>
internal sealed partial class OnlineBriefingMapCanvas : Control
{
    private static readonly Color SeaBg = new(0.055f, 0.102f, 0.158f, 1.0f);
    private static readonly Color LandFill = new(0.135f, 0.184f, 0.158f, 1.0f);
    private static readonly Color CoastInk = new(0.38f, 0.50f, 0.46f, 0.85f);
    private static readonly Color GridLine = new(0.55f, 0.66f, 0.72f, 0.16f);
    private static readonly Color AoLine = new(0.90f, 0.74f, 0.42f, 0.42f);
    private static readonly Color SubtleBorder = new(0.32f, 0.40f, 0.48f, 0.62f);
    private static readonly Color BrassAccent = new(0.90f, 0.74f, 0.42f, 1.0f);
    private static readonly Color TextIvory = new(0.95f, 0.94f, 0.90f, 1.0f);
    private static readonly Color TextMuted = new(0.70f, 0.77f, 0.82f, 1.0f);
    private static readonly Color AlliesColor = new(0.28f, 0.62f, 0.96f, 1.0f);
    private static readonly Color AxisColor = new(0.90f, 0.34f, 0.28f, 1.0f);
    private static readonly Color ContestedColor = new(0.98f, 0.76f, 0.22f, 1.0f);
    private static readonly Color ReconConfirmedColor = new(0.32f, 0.90f, 0.76f, 1.0f);
    private static readonly Color GciAlertColor = new(1.00f, 0.46f, 0.24f, 1.0f);
    private static readonly Color SupplyIntactColor = new(0.68f, 0.74f, 0.42f, 0.72f);
    private static readonly Color SupplyConvoyColor = new(0.98f, 0.82f, 0.30f, 0.94f);
    private static readonly Color SupplyDepotDmgColor = new(0.96f, 0.56f, 0.20f, 0.90f);
    private static readonly Color SupplyCutColor = new(0.94f, 0.26f, 0.24f, 0.95f);
    private static readonly Color ReadinessGoodColor = new(0.38f, 0.84f, 0.48f, 0.96f);
    private static readonly Color ParatroopDzColor = new(0.28f, 0.90f, 0.72f, 0.94f);

    private readonly OnlineBriefingMapModel _model;
    private readonly List<Rect2> _placedLabels = new(24);
    private Font _font = null!;
    private string _selectedCoalition = string.Empty, _selectedAirfieldId = string.Empty, _hoveredAirfieldId = string.Empty;

    public event Action<OnlineBriefingAirfield>? AirfieldClicked;
    public event Action<string?>? HoverTextChanged;

    public OnlineBriefingMapCanvas(OnlineBriefingMapModel model) => _model = model;

    public override void _Ready()
    {
        _font = ThemeDB.FallbackFont;
        MouseExited += () =>
        {
            if (_hoveredAirfieldId.Length > 0) { _hoveredAirfieldId = string.Empty; QueueRedraw(); }
            HoverTextChanged?.Invoke(null);
        };
    }

    public void SetSelection(string coalitionId, string airfieldId)
    {
        _selectedCoalition = coalitionId;
        _selectedAirfieldId = airfieldId;
        QueueRedraw();
    }

    public override void _GuiInput(InputEvent @event)
    {
        if (@event is InputEventMouseMotion mm)
        {
            if (_model.TryPickAirfield(mm.Position, Size, _selectedCoalition, out OnlineBriefingAirfield af))
            {
                if (!string.Equals(_hoveredAirfieldId, af.AirfieldId, StringComparison.OrdinalIgnoreCase)) { _hoveredAirfieldId = af.AirfieldId; QueueRedraw(); }
                bool isFriendlyHover = string.IsNullOrEmpty(_selectedCoalition)
                    || string.Equals(af.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase);
                if (isFriendlyHover && _model.TryGetAirfieldLogistics(af.AirfieldId, out OnlineLogisticsAirfield laf))
                {
                    int openPads = Math.Max(0, laf.TotalPadCount - laf.ClosedPadCount);
                    HoverTextChanged?.Invoke(string.Format(
                        CultureInfo.InvariantCulture, LocalizationService.Tr("online.logistics.hover_airfield_ext"),
                        _model.GetFullAirfieldName(af.AirfieldId), ReadyRoomPanel.LocalizeCoalitionName(af.Coalition, af.Coalition),
                        ReadyRoomPanel.FormatTierLabel(af.Tier), laf.ReadinessPercent, openPads, laf.TotalPadCount,
                        laf.SupplyRatePerMin.ToString("0.#", CultureInfo.InvariantCulture)));
                }
                else
                {
                    HoverTextChanged?.Invoke(string.Format(
                        CultureInfo.InvariantCulture, LocalizationService.Tr("online.ready.hover_airfield"),
                        _model.GetFullAirfieldName(af.AirfieldId), ReadyRoomPanel.LocalizeCoalitionName(af.Coalition, af.Coalition),
                        ReadyRoomPanel.FormatTierLabel(af.Tier), af.ReadinessPercent));
                }
            }
            else if (_model.TryPickStaticTarget(mm.Position, Size, out OnlineStaticTargetStatus tgt))
            {
                if (_hoveredAirfieldId.Length > 0) { _hoveredAirfieldId = string.Empty; QueueRedraw(); }
                HoverTextChanged?.Invoke(string.Format(
                    CultureInfo.InvariantCulture, LocalizationService.Tr("online.ready.hover_target"),
                    tgt.Name, ReadyRoomPanel.FormatTargetKindLabel(tgt.Kind),
                    tgt.Destroyed ? LocalizationService.Tr("online.obj.destroyed") : $"{tgt.HealthPercent}%"));
            }
            else if (_model.TryPickDynamicTask(mm.Position, Size, out OnlineDynamicTaskSlot task))
            {
                if (_hoveredAirfieldId.Length > 0) { _hoveredAirfieldId = string.Empty; QueueRedraw(); }
                string tag = task.RevealedByRecon
                    ? LocalizationService.Tr("online.task.recon_revealed")
                    : ((OnlineTaskKind)task.Kind == OnlineTaskKind.AerialRecon
                        ? LocalizationService.Tr("online.task.recon_search")
                        : ReadyRoomPanel.FormatDynamicTaskStatus((OnlineTaskStatus)task.Status));
                HoverTextChanged?.Invoke(string.Format(
                    CultureInfo.InvariantCulture,
                    LocalizationService.Tr("online.task.hover_detail"),
                    LocalizationService.Tr(task.TitleKey),
                    task.ProgressPercent,
                    ReadyRoomPanel.FormatRemainingMmSs(task.TimeRemainingS),
                    tag));
            }
            else if (_model.TryPickLogisticsLink(mm.Position, Size, out OnlineLogisticsLinkState link))
            {
                if (_hoveredAirfieldId.Length > 0) { _hoveredAirfieldId = string.Empty; QueueRedraw(); }
                string coal = ReadyRoomPanel.LocalizeCoalitionName(link.Coalition, link.Coalition);
                string corr = MultiplayerMain.FormatCorridorKind(link.CorridorKind);
                string stat = MultiplayerMain.FormatLogisticsStatus(link.Status);
                string name = MultiplayerMain.FormatLogisticsLinkName(link.Id);
                string linkText = link.RepairRemainingS > 1.0
                    ? string.Format(CultureInfo.InvariantCulture, LocalizationService.Tr("online.logistics.hover_link_repair"),
                        name, coal, corr, stat, ReadyRoomPanel.FormatRemainingMmSs(link.RepairRemainingS))
                    : string.Format(CultureInfo.InvariantCulture, LocalizationService.Tr("online.logistics.hover_link"),
                        name, coal, corr, stat, link.ThroughputPercent);
                HoverTextChanged?.Invoke(linkText);
            }
            else
            {
                if (_hoveredAirfieldId.Length > 0) { _hoveredAirfieldId = string.Empty; QueueRedraw(); }
                HoverTextChanged?.Invoke(null);
            }
        }
        else if (@event is InputEventMouseButton mb && mb.Pressed && mb.ButtonIndex == MouseButton.Left
            && _model.TryPickAirfield(mb.Position, Size, _selectedCoalition, out OnlineBriefingAirfield af))
        {
            AirfieldClicked?.Invoke(af);
            AcceptEvent();
        }
    }

    public override void _Draw()
    {
        if (_font is null || Size.X < 10.0f || Size.Y < 10.0f) return;
        _placedLabels.Clear();
        DrawRect(new Rect2(Vector2.Zero, Size), SeaBg);
        DrawLandAndCoastlines();
        DrawGraticuleAndAo();
        DrawFrontlineSectors();
        DrawLogisticsSupplyLinks();
        DrawGciSectorAlerts();
        DrawDynamicTasks();
        DrawStaticTargets();
        DrawAirfields();
        DrawRect(new Rect2(0.5f, 0.5f, Size.X - 1.0f, Size.Y - 1.0f), SubtleBorder, filled: false, width: 1.2f);
    }

    private void DrawLandAndCoastlines()
    {
        bool useSolomons = _model.Briefing is { } br
            && (string.Equals(br.EffectiveTheatreId, AirfieldCatalog.SolomonsTheatreId, StringComparison.OrdinalIgnoreCase)
                || (br.AoBounds.MinLat < 0.0 && br.AoBounds.MinLon > 140.0));
        WeatherMapPolyline[] polys = useSolomons ? SolomonsCoastlinesData.Polygons : EuropeanCoastlinesData.Polygons;
        var ptsBuf = new List<Vector2>(256);
        for (int i = 0; i < polys.Length; i++)
        {
            double[] pairs = polys[i].LatLonPairs;
            int count = pairs.Length / 2;
            if (count < 3) continue;
            bool anyInside = false;
            ptsBuf.Clear();
            for (int k = 0; k < count; k++)
            {
                Vector2 p = _model.Project(pairs[k * 2], pairs[k * 2 + 1], Size);
                if (p.X >= -60.0f && p.X <= Size.X + 60.0f && p.Y >= -60.0f && p.Y <= Size.Y + 60.0f) anyInside = true;
                if (ptsBuf.Count == 0 || ptsBuf[^1].DistanceSquaredTo(p) > 0.36f) ptsBuf.Add(p);
            }

            if (!anyInside || ptsBuf.Count < 3) continue;
            if (ptsBuf[0].DistanceSquaredTo(ptsBuf[^1]) <= 0.36f) ptsBuf.RemoveAt(ptsBuf.Count - 1);
            if (ptsBuf.Count < 3) continue;
            Vector2[] arr = ptsBuf.ToArray();
            if (Geometry2D.TriangulatePolygon(arr).Length >= 3) DrawColoredPolygon(arr, LandFill);
            DrawPolyline(arr, CoastInk, 1.2f, antialiased: true);
            DrawLine(arr[^1], arr[0], CoastInk, 1.2f, antialiased: true);
        }
    }

    private void DrawGraticuleAndAo()
    {
        _model.ComputeFittedBounds(Size, out double minLat, out double maxLat, out double minLon, out double maxLon);
        for (int lat = (int)Math.Ceiling(minLat); lat <= (int)Math.Floor(maxLat); lat++)
        {
            float y = _model.Project(lat, minLon, Size).Y;
            DrawLine(new Vector2(0.0f, y), new Vector2(Size.X, y), GridLine, 1.0f);
            DrawString(_font, new Vector2(4.0f, y - 3.0f), $"{Math.Abs(lat)}°{(lat >= 0 ? "N" : "S")}",
                HorizontalAlignment.Left, 40.0f, 9, new Color(0.70f, 0.78f, 0.84f, 0.65f));
        }

        for (int lon = (int)Math.Ceiling(minLon); lon <= (int)Math.Floor(maxLon); lon++)
        {
            float x = _model.Project(minLat, lon, Size).X;
            DrawLine(new Vector2(x, 0.0f), new Vector2(x, Size.Y), GridLine, 1.0f);
            string tag = lon == 0 ? "0°" : $"{Math.Abs(lon)}°{(lon > 0 ? "E" : "W")}";
            DrawString(_font, new Vector2(x + 3.0f, 12.0f), tag,
                HorizontalAlignment.Left, 36.0f, 9, new Color(0.70f, 0.78f, 0.84f, 0.65f));
        }

        if (_model.Briefing is { } br)
        {
            Vector2 tl = _model.Project(br.AoBounds.MaxLat, br.AoBounds.MinLon, Size);
            Vector2 brPt = _model.Project(br.AoBounds.MinLat, br.AoBounds.MaxLon, Size);
            DrawDashedRect(new Rect2(tl, brPt - tl), AoLine, 1.2f, 7.0f, 5.0f);
        }
    }

    private void DrawFrontlineSectors()
    {
        if (_model.Frontline is null) return;
        for (int i = 0; i < _model.Frontline.Sectors.Count; i++)
        {
            OnlineFrontlineSector s = _model.Frontline.Sectors[i];
            Vector2 p = _model.Project(s.Lat, s.Lon, Size);
            float r = Math.Clamp(_model.RadiusKmToPixels(s.RadiusKm, Size), 18.0f, 120.0f);
            Color col = CoalitionColor(s.OwnerCoalition);
            DrawCircle(p, r, new Color(col.R, col.G, col.B, 0.14f));
            DrawArc(p, r, 0.0f, Mathf.Tau, 48, new Color(col.R, col.G, col.B, 0.60f), 1.4f, antialiased: true);
            if (s.Contested) DrawDashedCircle(p, r + 3.0f, ContestedColor, 1.6f, 24);
            DrawString(_font, new Vector2(p.X - 64.0f, p.Y + r + 11.0f), s.Name,
                HorizontalAlignment.Center, 128.0f, 9, new Color(0.86f, 0.90f, 0.92f, 0.72f));
            if (_model.TryGetSectorLogistics(s.Id, out OnlineLogisticsSectorState ls))
            {
                DrawSectorParatroopOverlay(p, r, s, ls);
            }
        }
    }

    private void DrawSectorParatroopOverlay(Vector2 p, float r, OnlineFrontlineSector s, OnlineLogisticsSectorState ls)
    {
        if (ls.ParatroopDroppable)
        {
            bool friendlyHeld = _selectedCoalition.Length > 0 && !s.Contested
                && string.Equals(s.OwnerCoalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase);
            if (!friendlyHeld)
            {
                DrawDashedCircle(p, MathF.Max(11.0f, r * 0.64f), ParatroopDzColor, 1.6f, 18);
                DrawParachuteBadge(p + new Vector2(0.0f, -4.0f), 6.0f, ParatroopDzColor);
                PlaceLabel(p + new Vector2(0.0f, 4.0f), LocalizationService.Tr("online.transport.map_badge_drop"), ParatroopDzColor, 8);
            }
        }

        if (ls.ActiveChuteCount > 0)
        {
            float pulse = 0.74f + 0.26f * MathF.Sin((float)(Time.GetTicksMsec() * 0.006));
            Color chuteCol = new(0.42f, 0.98f, 0.80f, pulse);
            Vector2 cp = p + new Vector2(0.0f, -MathF.Min(r * 0.45f, 18.0f));
            DrawParachuteBadge(cp, 7.0f, chuteCol);
            PlaceLabel(cp, LocalizationService.Tr("online.transport.map_badge_chutes", ls.ActiveChuteCount), chuteCol, 9);
        }
    }

    private void DrawLogisticsSupplyLinks()
    {
        OnlineLogisticsStatePacket? log = _model.Logistics;
        if (log is null || log.Links.Count == 0) return;
        double nowMs = Time.GetTicksMsec();
        for (int i = 0; i < log.Links.Count; i++)
        {
            OnlineLogisticsLinkState l = log.Links[i];
            Vector2 a = _model.Project(l.FromLat, l.FromLon, Size), b = _model.Project(l.ToLat, l.ToLon, Size);
            if (a.DistanceSquaredTo(b) < 4.0f) continue;
            float alpha = _selectedCoalition.Length > 0 && !string.IsNullOrWhiteSpace(l.Coalition)
                && !string.Equals(l.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase) ? 0.58f : 1.0f;

            if (l.Status == LogisticsLinkStatus.ConvoyEnRoute)
            {
                Color c = new(SupplyConvoyColor.R, SupplyConvoyColor.G, SupplyConvoyColor.B, SupplyConvoyColor.A * alpha);
                DrawLine(a, b, c, 2.2f, antialiased: true);
                DrawSupplyChevron(a.Lerp(b, (float)((nowMs * 0.00022 + i * 0.23) % 1.0)), b - a, c);
            }
            else if (l.Status == LogisticsLinkStatus.DepotDamaged)
            {
                DrawDashedLine(a, b, new(SupplyDepotDmgColor.R, SupplyDepotDmgColor.G, SupplyDepotDmgColor.B, SupplyDepotDmgColor.A * alpha), 2.0f, 7.0f, 4.0f);
            }
            else if (l.Status is LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut)
            {
                Color c = new(SupplyCutColor.R, SupplyCutColor.G, SupplyCutColor.B, SupplyCutColor.A * alpha);
                DrawDashedLine(a, b, c, 2.0f, 5.0f, 5.0f);
                Vector2 mid = (a + b) * 0.5f;
                DrawLine(mid + new Vector2(-4.5f, -4.5f), mid + new Vector2(4.5f, 4.5f), c, 2.0f, antialiased: true);
                DrawLine(mid + new Vector2(-4.5f, 4.5f), mid + new Vector2(4.5f, -4.5f), c, 2.0f, antialiased: true);
                if (l.RepairRemainingS > 1.0) PlaceLabel(mid, ReadyRoomPanel.FormatRemainingMmSs(l.RepairRemainingS), c, 8);
            }
            else
            {
                Color c = new(SupplyIntactColor.R, SupplyIntactColor.G, SupplyIntactColor.B, SupplyIntactColor.A * alpha);
                if (l.CorridorKind == LogisticsCorridorKind.Sea) DrawDashedLine(a, b, c, 1.5f, 5.0f, 4.0f);
                else DrawLine(a, b, c, 1.6f, antialiased: true);
            }
        }
    }

    private void DrawSupplyChevron(Vector2 p, Vector2 dirRaw, Color c)
    {
        float len = dirRaw.Length();
        Vector2 fwd = len > 0.5f ? dirRaw / len : new Vector2(1.0f, 0.0f);
        Vector2 right = new(-fwd.Y, fwd.X);
        const float sz = 5.5f;
        DrawColoredPolygon([p + fwd * sz, p - fwd * (sz * 0.6f) + right * (sz * 0.72f), p - fwd * (sz * 0.6f) - right * (sz * 0.72f)], c);
    }

    private void DrawParachuteBadge(Vector2 c, float r, Color col)
    {
        DrawArc(c, r, Mathf.Pi, Mathf.Tau, 12, col, 1.8f, antialiased: true);
        Vector2 foot = c + new Vector2(0.0f, r * 1.15f);
        DrawLine(c + new Vector2(-r * 0.85f, 0.0f), foot, col, 1.1f, antialiased: true);
        DrawLine(c, foot, col, 1.1f, antialiased: true);
        DrawLine(c + new Vector2(r * 0.85f, 0.0f), foot, col, 1.1f, antialiased: true);
        DrawCircle(foot, 1.8f, col);
    }

    private void DrawGciSectorAlerts()
    {
        IReadOnlyList<OnlineGciSectorAlert> alerts = _model.ActiveGciAlerts;
        if (alerts.Count == 0) return;
        float pulse = 0.75f + 0.25f * MathF.Sin((float)(Time.GetTicksMsec() * 0.0045));
        for (int i = 0; i < alerts.Count; i++)
        {
            OnlineGciSectorAlert a = alerts[i];
            float alpha = (float)a.Intensity01;
            if (alpha <= 0.02f) continue;
            Vector2 p = _model.Project(a.SectorLat, a.SectorLon, Size);
            float r = Math.Clamp(_model.RadiusKmToPixels(a.SectorRadiusKm, Size), 22.0f, 125.0f);
            bool radarLost = a.Kind == OnlineGciCalloutKind.RadarLost;
            Color col = radarLost ? AxisColor : (a.Kind == OnlineGciCalloutKind.TaskAssigned ? BrassAccent : GciAlertColor);
            DrawCircle(p, r, new Color(col.R, col.G, col.B, (radarLost ? 0.16f : 0.09f) * alpha));
            DrawDashedCircle(p, r + 4.0f, new Color(col.R, col.G, col.B, 0.85f * alpha * pulse), 2.0f, 20);
            string tag = radarLost
                ? LocalizationService.Tr("online.gci.radar_lost_badge")
                : (a.Kind == OnlineGciCalloutKind.TaskAssigned
                    ? LocalizationService.Tr("online.gci.legend_alert")
                    : (a.AltitudeAngels > 0
                        ? LocalizationService.Tr("online.gci.sector_alert", string.Create(CultureInfo.InvariantCulture, $"{a.BearingDeg:000}"), a.AltitudeAngels)
                        : string.Create(CultureInfo.InvariantCulture, $"{LocalizationService.Tr("online.gci.legend_alert")} {a.BearingDeg:000}°")));
            PlaceLabel(p + new Vector2(0.0f, -r - 4.0f), tag, new Color(col.R, col.G, col.B, MathF.Min(1.0f, alpha * 1.2f)), 9);
        }
    }

    private void DrawDynamicTasks()
    {
        if (_model.Objectives is null || _model.Objectives.DynamicTasks.Count == 0) return;
        for (int i = 0; i < _model.Objectives.DynamicTasks.Count; i++)
        {
            OnlineDynamicTaskSlot t = _model.Objectives.DynamicTasks[i];
            if ((OnlineTaskStatus)t.Status != OnlineTaskStatus.Active && !t.RevealedByRecon) continue;
            Vector2 p = _model.Project(t.Lat, t.Lon, Size);
            float r = Math.Clamp(_model.RadiusKmToPixels(Math.Max(0.5, t.RadiusM * 0.001), Size), 10.0f, 72.0f);
            bool recon = (OnlineTaskKind)t.Kind == OnlineTaskKind.AerialRecon;
            Color col = t.RevealedByRecon ? ReconConfirmedColor : (recon ? ContestedColor : BrassAccent);
            DrawCircle(p, r, new Color(col.R, col.G, col.B, t.RevealedByRecon ? 0.14f : 0.08f));
            DrawDashedCircle(p, r, new Color(col.R, col.G, col.B, 0.85f), t.RevealedByRecon ? 1.8f : 1.3f, 18);
            if (t.RevealedByRecon)
            {
                DrawArc(p, 5.5f, 0.0f, Mathf.Tau, 16, ReconConfirmedColor, 1.6f, antialiased: true);
                DrawLine(p + new Vector2(-7, 0), p + new Vector2(7, 0), ReconConfirmedColor, 1.2f, antialiased: true);
                DrawLine(p + new Vector2(0, -7), p + new Vector2(0, 7), ReconConfirmedColor, 1.2f, antialiased: true);
                PlaceLabel(p, LocalizationService.Tr("online.task.recon_revealed"), ReconConfirmedColor, 9);
            }
        }
    }

    private void DrawStaticTargets()
    {
        if (_model.Objectives is null) return;
        for (int i = 0; i < _model.Objectives.StaticTargets.Count; i++)
        {
            OnlineStaticTargetStatus t = _model.Objectives.StaticTargets[i];
            Vector2 p = _model.Project(t.Lat, t.Lon, Size);
            Color col = CoalitionColor(t.OwnerCoalition);
            if (t.Destroyed)
            {
                Color dim = new(0.55f, 0.58f, 0.62f, 0.75f);
                DrawLine(p + new Vector2(-4, -4), p + new Vector2(4, 4), dim, 1.5f, antialiased: true);
                DrawLine(p + new Vector2(-4, 4), p + new Vector2(4, -4), dim, 1.5f, antialiased: true);
                continue;
            }

            const float d = 4.5f;
            Vector2[] poly = [p + new Vector2(0, -d), p + new Vector2(d, 0), p + new Vector2(0, d), p + new Vector2(-d, 0)];
            DrawColoredPolygon(poly, new Color(0.05f, 0.06f, 0.08f, 0.90f));
            DrawPolyline([poly[0], poly[1], poly[2], poly[3], poly[0]], col, 1.5f, antialiased: true);
            DrawRect(new Rect2(p.X - 6.0f, p.Y + 6.0f, 12.0f, 2.5f), new Color(0.05f, 0.07f, 0.09f, 0.85f));
            DrawRect(new Rect2(p.X - 6.0f, p.Y + 6.0f, 12.0f * (t.HealthPercent / 100.0f), 2.5f), col);
        }
    }

    private void DrawAirfields()
    {
        if (_model.Briefing is null) return;
        // Reserve every airfield icon footprint first so no text pill covers another base marker.
        for (int i = 0; i < _model.Briefing.Airfields.Count; i++)
        {
            Vector2 ap = _model.Project(_model.Briefing.Airfields[i].Lat, _model.Briefing.Airfields[i].Lon, Size);
            _placedLabels.Add(new Rect2(ap.X - 10.0f, ap.Y - 10.0f, 20.0f, 20.0f));
        }

        for (int i = 0; i < _model.Briefing.Airfields.Count; i++)
        {
            OnlineBriefingAirfield af = _model.Briefing.Airfields[i];
            Vector2 p = _model.Project(af.Lat, af.Lon, Size);
            bool selected = string.Equals(af.AirfieldId, _selectedAirfieldId, StringComparison.OrdinalIgnoreCase);
            bool hovered = string.Equals(af.AirfieldId, _hoveredAirfieldId, StringComparison.OrdinalIgnoreCase);
            bool friendly = string.Equals(af.Coalition, _selectedCoalition, StringComparison.OrdinalIgnoreCase);
            Color col = CoalitionColor(af.Coalition);

            if (selected && af.HasAirSpawnGate)
            {
                Vector2 gateP = _model.Project(af.AirGateLat, af.AirGateLon, Size);
                double gRad = af.AirGateHeadingDeg * (Math.PI / 180.0);
                Vector2 gateDir = new((float)Math.Sin(gRad), (float)-Math.Cos(gRad));
                Vector2 gateTip = gateP + gateDir * 18.0f;
                DrawDashedLine(p, gateP, BrassAccent, 1.5f, 6.0f, 4.0f);
                DrawLine(gateP, gateTip, BrassAccent, 2.0f, antialiased: true);
                DrawSupplyChevron(gateTip, gateDir, BrassAccent);
                DrawArc(gateP, 6.5f, 0.0f, Mathf.Tau, 20, BrassAccent, 1.6f, antialiased: true);
                DrawCircle(gateP, 2.5f, BrassAccent);
                PlaceLabel(gateP, $"AIR GATE {(int)af.AirGateAltitudeM}m", BrassAccent, 9);
            }

            if (selected)
            {
                DrawCircle(p, 14.0f, new Color(BrassAccent.R, BrassAccent.G, BrassAccent.B, 0.22f));
                DrawArc(p, 13.5f, 0.0f, Mathf.Tau, 28, BrassAccent, 2.2f, antialiased: true);
            }
            else if (hovered)
            {
                DrawArc(p, 11.5f, 0.0f, Mathf.Tau, 24, Colors.White, 1.6f, antialiased: true);
            }

            float radius = friendly ? 7.5f : 6.0f;
            DrawCircle(p, radius, new Color(0.05f, 0.07f, 0.10f, 0.94f));
            DrawArc(p, radius, 0.0f, Mathf.Tau, 24, af.Operational ? col : TextMuted, selected ? 2.2f : 1.7f, antialiased: true);
            double hdgRad = _model.GetRunwayHeadingDeg(af.AirfieldId) * (Math.PI / 180.0);
            Vector2 rwy = new Vector2((float)Math.Sin(hdgRad), (float)-Math.Cos(hdgRad)) * (radius - 2.0f);
            DrawLine(p - rwy, p + rwy, af.Operational ? Colors.White : TextMuted, 2.0f, antialiased: true);

            string tierChar = af.Tier == AirfieldTier.Strategic ? "S" : af.Tier == AirfieldTier.Tactical ? "T" : "F";
            PlaceLabel(p, $"[{tierChar}] {_model.GetShortAirfieldName(af.AirfieldId)}", selected ? BrassAccent : (friendly ? TextIvory : TextMuted), selected ? 10 : 9);

            if ((friendly || _selectedCoalition.Length == 0)
                && _model.TryGetAirfieldLogistics(af.AirfieldId, out OnlineLogisticsAirfield laf))
            {
                const float barW = 24.0f;
                const float barH = 3.5f;
                float bx = p.X - barW * 0.5f;
                float by = p.Y + radius + 3.0f;
                Color rCol = laf.ReadinessPercent >= 70 ? ReadinessGoodColor : (laf.ReadinessPercent >= 30 ? ContestedColor : AxisColor);
                DrawRect(new Rect2(bx - 1.0f, by - 1.0f, barW + 2.0f, barH + 2.0f), new Color(0.04f, 0.06f, 0.08f, 0.92f));
                DrawRect(new Rect2(bx, by, barW * (laf.ReadinessPercent / 100.0f), barH), rCol);

                if (laf.ClosedPadCount > 0)
                {
                    Vector2 wc = p + new Vector2(radius + 4.5f, -radius);
                    DrawColoredPolygon([wc + new Vector2(0, -4.5f), wc + new Vector2(4.5f, 3.5f), wc + new Vector2(-4.5f, 3.5f)], AxisColor);
                    DrawLine(wc + new Vector2(0, -2.0f), wc + new Vector2(0, 1.0f), Colors.White, 1.3f);
                }

                if (laf.NeedsResupply)
                {
                    Vector2 sc = p + new Vector2(-radius - 4.5f, -radius);
                    DrawCircle(sc, 4.2f, new Color(0.05f, 0.07f, 0.09f, 0.92f));
                    DrawArc(sc, 4.2f, 0.0f, Mathf.Tau, 12, BrassAccent, 1.3f, antialiased: true);
                    DrawLine(sc + new Vector2(-2.2f, 0.0f), sc + new Vector2(2.2f, 0.0f), BrassAccent, 1.2f);
                    DrawLine(sc + new Vector2(0.0f, -2.2f), sc + new Vector2(0.0f, 2.2f), BrassAccent, 1.2f);
                }
            }
        }
    }

    private void PlaceLabel(Vector2 anchor, string text, Color color, int fontSize)
    {
        float textW = _font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, fontSize).X;
        float w = MathF.Min(164.0f, textW + 8.0f);
        float h = fontSize + 5.0f;
        Vector2[] candidates =
        [
            new(anchor.X + 12.0f, anchor.Y - h * 0.5f),
            new(anchor.X - w * 0.5f, anchor.Y - 13.0f - h),
            new(anchor.X - 12.0f - w, anchor.Y - h * 0.5f),
            new(anchor.X - w * 0.5f, anchor.Y + 13.0f),
            new(anchor.X + 10.0f, anchor.Y - 13.0f - h),
            new(anchor.X - 10.0f - w, anchor.Y + 11.0f),
            new(anchor.X + 10.0f, anchor.Y + 11.0f),
            new(anchor.X - 10.0f - w, anchor.Y - 13.0f - h),
        ];

        Rect2 chosen = ClampLabel(candidates[0], w, h);
        for (int c = 0; c < candidates.Length; c++)
        {
            Rect2 rect = ClampLabel(candidates[c], w, h);
            bool overlaps = false;
            for (int j = 0; j < _placedLabels.Count; j++)
                if (rect.Intersects(_placedLabels[j])) { overlaps = true; break; }
            if (!overlaps) { chosen = rect; break; }
        }

        _placedLabels.Add(chosen);
        DrawRect(chosen, new Color(0.04f, 0.06f, 0.085f, 0.84f));
        DrawString(_font, new Vector2(chosen.Position.X + 4.0f, chosen.Position.Y + fontSize + 1.0f),
            text, HorizontalAlignment.Left, w - 6.0f, fontSize, color);
    }

    private Rect2 ClampLabel(Vector2 pos, float w, float h) => new(
        Mathf.Clamp(pos.X, 4.0f, MathF.Max(4.0f, Size.X - w - 4.0f)),
        Mathf.Clamp(pos.Y, 16.0f, MathF.Max(16.0f, Size.Y - h - 4.0f)), w, h);

    private Color CoalitionColor(string coalitionId) =>
        _model.Briefing is { } br && br.Coalitions.Count > 0 && string.Equals(br.Coalitions[0].Id, coalitionId, StringComparison.OrdinalIgnoreCase)
            ? AlliesColor
            : (string.IsNullOrWhiteSpace(coalitionId) ? ContestedColor : AxisColor);

    private void DrawDashedRect(Rect2 r, Color col, float w, float dash, float gap)
    {
        DrawDashedLine(r.Position, new Vector2(r.End.X, r.Position.Y), col, w, dash, gap);
        DrawDashedLine(new Vector2(r.End.X, r.Position.Y), r.End, col, w, dash, gap);
        DrawDashedLine(r.End, new Vector2(r.Position.X, r.End.Y), col, w, dash, gap);
        DrawDashedLine(new Vector2(r.Position.X, r.End.Y), r.Position, col, w, dash, gap);
    }

    private void DrawDashedLine(Vector2 a, Vector2 b, Color col, float w, float dash, float gap)
    {
        Vector2 d = b - a;
        float len = d.Length();
        if (len < 1.0f) return;
        Vector2 dir = d / len;
        for (float s = 0.0f; s < len; s += dash + gap)
            DrawLine(a + dir * s, a + dir * MathF.Min(s + dash, len), col, w, antialiased: true);
    }

    private void DrawDashedCircle(Vector2 c, float r, Color col, float w, int segs)
    {
        float step = Mathf.Tau / segs;
        for (int i = 0; i < segs; i += 2) DrawArc(c, r, i * step, (i + 1) * step, 4, col, w, antialiased: true);
    }
}

/// <summary>Coarse fading radar GCI sector alert for kneeboard and briefing map (ADR-0063 / Spec 0128 / Spec 0172; zero GPS pins).</summary>
public readonly record struct OnlineGciSectorAlert(
    string SectorId, string SectorName, double SectorLat, double SectorLon, double SectorRadiusKm,
    OnlineGciCalloutKind Kind, ushort BearingDeg, ushort RangeKm, byte AltitudeAngels, byte HeadingOctant,
    byte ContactSize, double RemainingSeconds, double MaxDurationSeconds,
    double ReportedLat = 0.0, double ReportedLon = 0.0, bool HasReportedPoint = false)
{
    public double Intensity01 => MaxDurationSeconds > 1e-3 ? Math.Clamp(RemainingSeconds / MaxDurationSeconds, 0.0, 1.0) : 0.0;
}

/// <summary>
/// Pure view-bounds, aspect-preserving equirectangular projection, marker hit-testing,
/// airfield naming, and METAR summary model for the Online Ready Room Briefing Map
/// (ADR-0063 / Spec 0127). Keeps <see cref="KneeboardMapModel"/> untouched at its line cap.
/// </summary>
public sealed class OnlineBriefingMapModel
{
    public const double BoundsPaddingFraction = 0.10;
    private const double MetersPerDegreeLat = 111_132.92;
    private const double KnotsPerMs = 1.9438444924406;

    public OnlineBriefingPacket? Briefing { get; private set; }
    public OnlineFrontlinePacket? Frontline { get; private set; }
    public OnlineObjectivePacket? Objectives { get; private set; }
    public OnlineLogisticsStatePacket? Logistics { get; private set; }
    public AirfieldCatalog? AirfieldCatalog { get; private set; }
    public IReadOnlyList<OnlineGciSectorAlert> ActiveGciAlerts { get; private set; } = Array.Empty<OnlineGciSectorAlert>();

    public double ViewMinLat { get; private set; } = 48.0;
    public double ViewMaxLat { get; private set; } = 52.0;
    public double ViewMinLon { get; private set; } = -2.5;
    public double ViewMaxLon { get; private set; } = 2.5;
    public double CenterLat { get; private set; } = 50.0;
    public double CosCenterLat { get; private set; } = 0.6428;

    private readonly Dictionary<string, string> _shortNames = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, string> _fullNames = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, double> _runwayHeadings = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, OnlineLogisticsAirfield> _logisticsAirfields = new(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, OnlineLogisticsSectorState> _logisticsSectors = new(StringComparer.OrdinalIgnoreCase);

    public void UpdateState(
        OnlineBriefingPacket? briefing,
        OnlineFrontlinePacket? frontline,
        OnlineObjectivePacket? objectives,
        AirfieldCatalog? airfieldCatalog)
    {
        Briefing = briefing;
        Frontline = frontline;
        Objectives = objectives;
        AirfieldCatalog = airfieldCatalog;
        RebuildNameCaches();
        RecomputeViewBounds();
    }

    public void UpdateFrontline(OnlineFrontlinePacket? frontline)
    {
        Frontline = frontline;
        RecomputeViewBounds();
    }

    public void UpdateObjectives(OnlineObjectivePacket? objectives)
    {
        Objectives = objectives;
        RecomputeViewBounds();
    }

    public void SetGciAlerts(IReadOnlyList<OnlineGciSectorAlert>? alerts) =>
        ActiveGciAlerts = alerts ?? Array.Empty<OnlineGciSectorAlert>();

    public void UpdateLogistics(OnlineLogisticsStatePacket? logistics)
    {
        Logistics = logistics;
        _logisticsAirfields.Clear();
        _logisticsSectors.Clear();
        if (logistics is null) return;
        for (int i = 0; i < logistics.Airfields.Count; i++)
            if (!string.IsNullOrWhiteSpace(logistics.Airfields[i].AirfieldId)) _logisticsAirfields[logistics.Airfields[i].AirfieldId] = logistics.Airfields[i];
        for (int i = 0; i < logistics.Sectors.Count; i++)
            if (!string.IsNullOrWhiteSpace(logistics.Sectors[i].SectorId)) _logisticsSectors[logistics.Sectors[i].SectorId] = logistics.Sectors[i];
    }

    public bool TryGetAirfieldLogistics(string airfieldId, out OnlineLogisticsAirfield state) =>
        !string.IsNullOrWhiteSpace(airfieldId) && _logisticsAirfields.TryGetValue(airfieldId, out state)
            ? true : (state = default) == default && false;

    public bool TryGetSectorLogistics(string sectorId, out OnlineLogisticsSectorState state) =>
        !string.IsNullOrWhiteSpace(sectorId) && _logisticsSectors.TryGetValue(sectorId, out state)
            ? true : (state = default) == default && false;

    public string GetShortAirfieldName(string airfieldId)
    {
        if (string.IsNullOrWhiteSpace(airfieldId))
        {
            return string.Empty;
        }

        if (_shortNames.TryGetValue(airfieldId, out string? cached))
        {
            return cached;
        }

        return ShortenDisplayName(airfieldId);
    }

    public string GetFullAirfieldName(string airfieldId)
    {
        if (string.IsNullOrWhiteSpace(airfieldId))
        {
            return string.Empty;
        }

        if (_fullNames.TryGetValue(airfieldId, out string? cached))
        {
            return cached;
        }

        return airfieldId;
    }

    public double GetRunwayHeadingDeg(string airfieldId) =>
        !string.IsNullOrWhiteSpace(airfieldId) && _runwayHeadings.TryGetValue(airfieldId, out double hdg)
            ? hdg
            : 270.0;

    /// <summary>
    /// Computes effective aspect-matched geographic bounds inside <paramref name="canvasSize"/>
    /// so coastlines, sectors, and rear bases keep true proportions without distortion.
    /// </summary>
    public void ComputeFittedBounds(
        Vector2 canvasSize,
        out double minLat,
        out double maxLat,
        out double minLon,
        out double maxLon)
    {
        minLat = ViewMinLat;
        maxLat = ViewMaxLat;
        minLon = ViewMinLon;
        maxLon = ViewMaxLon;

        if (canvasSize.X <= 4.0f || canvasSize.Y <= 4.0f)
        {
            return;
        }

        double latSpan = Math.Max(0.25, maxLat - minLat);
        double lonSpan = Math.Max(0.25, maxLon - minLon);
        double scaledLonSpan = lonSpan * CosCenterLat;
        double geoAspect = scaledLonSpan / latSpan;
        double canvasAspect = canvasSize.X / canvasSize.Y;

        double midLat = 0.5 * (minLat + maxLat);
        double midLon = 0.5 * (minLon + maxLon);

        if (canvasAspect > geoAspect)
        {
            double targetLonSpan = (latSpan * canvasAspect) / CosCenterLat;
            minLon = midLon - targetLonSpan * 0.5;
            maxLon = midLon + targetLonSpan * 0.5;
        }
        else
        {
            double targetLatSpan = scaledLonSpan / canvasAspect;
            minLat = midLat - targetLatSpan * 0.5;
            maxLat = midLat + targetLatSpan * 0.5;
        }
    }

    public Vector2 Project(double lat, double lon, Vector2 canvasSize)
    {
        ComputeFittedBounds(canvasSize, out double minLat, out double maxLat, out double minLon, out double maxLon);
        double u = (lon - minLon) / Math.Max(1e-6, maxLon - minLon);
        double v = (maxLat - lat) / Math.Max(1e-6, maxLat - minLat);
        return new Vector2((float)(u * canvasSize.X), (float)(v * canvasSize.Y));
    }

    public float RadiusKmToPixels(double radiusKm, Vector2 canvasSize)
    {
        ComputeFittedBounds(canvasSize, out double minLat, out double maxLat, out _, out _);
        double kmPerCanvasH = Math.Max(1e-3, (maxLat - minLat) * (MetersPerDegreeLat / 1000.0));
        return (float)(radiusKm / kmPerCanvasH * canvasSize.Y);
    }

    public bool TryPickAirfield(
        Vector2 point,
        Vector2 canvasSize,
        string? preferredCoalition,
        out OnlineBriefingAirfield picked,
        float maxRadiusPx = 24.0f)
    {
        picked = default;
        if (Briefing is null || Briefing.Airfields.Count == 0)
        {
            return false;
        }

        float bestScore = float.MaxValue;
        int bestIndex = -1;
        float maxDistSq = maxRadiusPx * maxRadiusPx;

        for (int i = 0; i < Briefing.Airfields.Count; i++)
        {
            OnlineBriefingAirfield af = Briefing.Airfields[i];
            Vector2 p = Project(af.Lat, af.Lon, canvasSize);
            float distSq = p.DistanceSquaredTo(point);
            if (distSq > maxDistSq)
            {
                continue;
            }

            float dist = MathF.Sqrt(distSq);
            bool isPreferred = !string.IsNullOrWhiteSpace(preferredCoalition)
                && string.Equals(af.Coalition, preferredCoalition, StringComparison.OrdinalIgnoreCase);
            float score = isPreferred ? dist * 0.85f : dist;
            if (score < bestScore)
            {
                bestScore = score;
                bestIndex = i;
            }
        }

        if (bestIndex < 0)
        {
            return false;
        }

        picked = Briefing.Airfields[bestIndex];
        return true;
    }

    public bool TryPickStaticTarget(
        Vector2 point,
        Vector2 canvasSize,
        out OnlineStaticTargetStatus picked,
        float maxRadiusPx = 18.0f)
    {
        picked = default;
        if (Objectives is null || Objectives.StaticTargets.Count == 0)
        {
            return false;
        }

        float bestDistSq = maxRadiusPx * maxRadiusPx;
        int bestIndex = -1;
        for (int i = 0; i < Objectives.StaticTargets.Count; i++)
        {
            OnlineStaticTargetStatus t = Objectives.StaticTargets[i];
            Vector2 p = Project(t.Lat, t.Lon, canvasSize);
            float distSq = p.DistanceSquaredTo(point);
            if (distSq <= bestDistSq)
            {
                bestDistSq = distSq;
                bestIndex = i;
            }
        }

        if (bestIndex < 0)
        {
            return false;
        }

        picked = Objectives.StaticTargets[bestIndex];
        return true;
    }

    public bool TryPickDynamicTask(Vector2 point, Vector2 canvasSize, out OnlineDynamicTaskSlot picked, float maxRadiusPx = 28.0f)
    {
        picked = default;
        if (Objectives is null || Objectives.DynamicTasks.Count == 0) return false;
        float bestDistSq = maxRadiusPx * maxRadiusPx;
        int bestIndex = -1;
        for (int i = 0; i < Objectives.DynamicTasks.Count; i++)
        {
            OnlineDynamicTaskSlot t = Objectives.DynamicTasks[i];
            if ((OnlineTaskStatus)t.Status != OnlineTaskStatus.Active && !t.RevealedByRecon) continue;
            float distSq = Project(t.Lat, t.Lon, canvasSize).DistanceSquaredTo(point);
            if (distSq <= bestDistSq) { bestDistSq = distSq; bestIndex = i; }
        }
        if (bestIndex < 0) return false;
        picked = Objectives.DynamicTasks[bestIndex];
        return true;
    }

    public bool TryPickLogisticsLink(Vector2 point, Vector2 canvasSize, out OnlineLogisticsLinkState picked, float maxDistPx = 10.0f)
    {
        picked = default;
        if (Logistics is null || Logistics.Links.Count == 0) return false;
        float bestDistSq = maxDistPx * maxDistPx;
        int bestIndex = -1;
        for (int i = 0; i < Logistics.Links.Count; i++)
        {
            OnlineLogisticsLinkState l = Logistics.Links[i];
            Vector2 a = Project(l.FromLat, l.FromLon, canvasSize);
            Vector2 b = Project(l.ToLat, l.ToLon, canvasSize);
            Vector2 ab = b - a;
            float lenSq = ab.LengthSquared();
            if (lenSq < 1.0f) continue;
            float t = Math.Clamp((point - a).Dot(ab) / lenSq, 0.0f, 1.0f);
            float dSq = point.DistanceSquaredTo(a + ab * t);
            if (dSq <= bestDistSq) { bestDistSq = dSq; bestIndex = i; }
        }

        if (bestIndex < 0) return false;
        picked = Logistics.Links[bestIndex];
        return true;
    }

    public static string FormatMetarSummary(
        WeatherPreset? preset,
        string airfieldName,
        double latDeg,
        double lonDeg,
        double runwayHeadingDeg,
        double simTimeSec)
    {
        if (preset is null)
        {
            return LocalizationService.Tr("online.weather.no_data");
        }

        WeatherPreviewCell cell = WeatherMapPreviewModel.InspectAt(preset, latDeg, lonDeg, simTimeSec);
        double windKt = cell.WindSpeedMs * KnotsPerMs;
        double windKmh = cell.WindSpeedMs * 3.6;
        double relRad = (cell.WindDirectionDeg - runwayHeadingDeg) * DeterministicMath.DegToRad;
        double crossKt = Math.Abs(windKt * Math.Sin(relRad));
        double headKt = windKt * Math.Cos(relRad);

        string cloudSummary = cell.TotalCloudCoverage > 0.05
            ? string.Format(
                CultureInfo.InvariantCulture,
                "{0:F0}% @ {1:F0} m",
                cell.TotalCloudCoverage * 100.0,
                cell.LowestCloudBaseMslM)
            : LocalizationService.Tr("weather.map.clear");

        string surfaceKey = cell.PrecipitationIntensity > 0.05
            ? (cell.TemperatureC <= 0.5 ? "online.weather.runway_snow" : "online.weather.runway_wet")
            : "online.weather.runway_dry";
        string runwayCond = LocalizationService.Tr(surfaceKey);

        string windLine = string.Format(
            CultureInfo.InvariantCulture,
            LocalizationService.Tr("online.weather.metar_wind"),
            string.Format(CultureInfo.InvariantCulture, "{0:000}", ((int)Math.Round(cell.WindDirectionDeg) % 360 + 360) % 360),
            string.Format(CultureInfo.InvariantCulture, "{0:F0}", windKt),
            string.Format(CultureInfo.InvariantCulture, "{0:F0}", windKmh),
            string.Format(CultureInfo.InvariantCulture, "{0:F0}", crossKt),
            string.Format(CultureInfo.InvariantCulture, "{0:+0;-0;0}", headKt));

        string skyLine = string.Format(
            CultureInfo.InvariantCulture,
            LocalizationService.Tr("online.weather.metar_sky"),
            string.Format(CultureInfo.InvariantCulture, "{0:0.#}", cell.VisibilityKm),
            cloudSummary,
            string.Format(CultureInfo.InvariantCulture, "{0:+0.0;-0.0;0.0}", cell.TemperatureC),
            string.Format(CultureInfo.InvariantCulture, "{0:F0}", cell.EstimatedPressureHpa),
            runwayCond);

        return $"{airfieldName}\n{windLine}\n{skyLine}";
    }

    private void RebuildNameCaches()
    {
        _shortNames.Clear();
        _fullNames.Clear();
        _runwayHeadings.Clear();
        if (Briefing is null)
        {
            return;
        }

        for (int i = 0; i < Briefing.Airfields.Count; i++)
        {
            string id = Briefing.Airfields[i].AirfieldId;
            AirfieldSpec? spec = AirfieldCatalog?.FindById(id);
            string full = spec is not null && !string.IsNullOrWhiteSpace(spec.Name)
                ? spec.Name
                : FormatSlugFallback(id);
            _fullNames[id] = full;
            _shortNames[id] = ShortenDisplayName(full);
            if (spec?.Runways is { Length: > 0 } runways)
            {
                _runwayHeadings[id] = runways[0].HeadingDeg;
            }
        }
    }

    private void RecomputeViewBounds()
    {
        if (Briefing is null)
        {
            return;
        }

        double minLat = Briefing.AoBounds.MinLat;
        double maxLat = Briefing.AoBounds.MaxLat;
        double minLon = Briefing.AoBounds.MinLon;
        double maxLon = Briefing.AoBounds.MaxLon;

        // Union ALL operation airfields (including rear bases like fr-les-mureaux-airfield outside aoBounds)
        // and optional air-spawn gates so every base stays cleanly inside the clickable map canvas.
        for (int i = 0; i < Briefing.Airfields.Count; i++)
        {
            OnlineBriefingAirfield af = Briefing.Airfields[i];
            Expand(ref minLat, ref maxLat, ref minLon, ref maxLon, af.Lat, af.Lon);
            if (af.HasAirSpawnGate)
            {
                Expand(ref minLat, ref maxLat, ref minLon, ref maxLon, af.AirGateLat, af.AirGateLon);
            }
        }

        if (Frontline is not null)
        {
            for (int i = 0; i < Frontline.Sectors.Count; i++)
            {
                OnlineFrontlineSector s = Frontline.Sectors[i];
                Expand(ref minLat, ref maxLat, ref minLon, ref maxLon, s.Lat, s.Lon);
            }
        }

        if (Objectives is not null)
        {
            for (int i = 0; i < Objectives.StaticTargets.Count; i++)
            {
                OnlineStaticTargetStatus t = Objectives.StaticTargets[i];
                Expand(ref minLat, ref maxLat, ref minLon, ref maxLon, t.Lat, t.Lon);
            }
        }

        double latPad = Math.Max(0.15, (maxLat - minLat) * BoundsPaddingFraction);
        double lonPad = Math.Max(0.20, (maxLon - minLon) * BoundsPaddingFraction);

        ViewMinLat = Math.Clamp(minLat - latPad, -85.0, 85.0);
        ViewMaxLat = Math.Clamp(maxLat + latPad, -85.0, 85.0);
        ViewMinLon = Math.Clamp(minLon - lonPad, -180.0, 180.0);
        ViewMaxLon = Math.Clamp(maxLon + lonPad, -180.0, 180.0);
        CenterLat = 0.5 * (ViewMinLat + ViewMaxLat);
        CosCenterLat = Math.Clamp(Math.Cos(CenterLat * DeterministicMath.DegToRad), 0.25, 1.0);
    }

    private static void Expand(
        ref double minLat,
        ref double maxLat,
        ref double minLon,
        ref double maxLon,
        double lat,
        double lon)
    {
        if (!double.IsFinite(lat) || !double.IsFinite(lon))
        {
            return;
        }

        if (lat < minLat) minLat = lat;
        if (lat > maxLat) maxLat = lat;
        if (lon < minLon) minLon = lon;
        if (lon > maxLon) maxLon = lon;
    }

    private static string ShortenDisplayName(string raw)
    {
        string s = raw.Trim();
        int parenIdx = s.IndexOf('(');
        if (parenIdx > 2)
        {
            s = s[..parenIdx].TrimEnd();
        }

        s = s.Replace("Advanced Landing Ground ", "ALG ", StringComparison.OrdinalIgnoreCase);
        s = s.Replace(" Aerodrome", "", StringComparison.OrdinalIgnoreCase);
        s = s.Replace(" Airfield", "", StringComparison.OrdinalIgnoreCase);
        s = s.Replace("Saint-Pierre-du-Mont", "St-Pierre", StringComparison.OrdinalIgnoreCase);
        s = s.Replace("Sainte-Croix-sur-Mer", "Ste-Croix", StringComparison.OrdinalIgnoreCase);
        if (s.Length > 20)
        {
            s = s[..19].TrimEnd() + ".";
        }

        return s;
    }

    private static string FormatSlugFallback(string slug)
    {
        string[] parts = slug.Split('-', StringSplitOptions.RemoveEmptyEntries);
        for (int i = 0; i < parts.Length; i++)
        {
            if (parts[i].Length > 0)
            {
                parts[i] = char.ToUpperInvariant(parts[i][0]) + parts[i][1..];
            }
        }

        return string.Join(' ', parts);
    }
}
