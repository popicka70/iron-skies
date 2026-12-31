using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Map;

internal sealed partial class NavigationChartRenderer
{
    private static readonly Color SupplyIntactCol = new(0.46f, 0.56f, 0.24f, 0.78f);
    private static readonly Color SupplyConvoyCol = new(0.95f, 0.78f, 0.24f, 0.94f);
    private static readonly Color SupplyDepotDmgCol = new(0.92f, 0.52f, 0.16f, 0.90f);
    private static readonly Color SupplyCutCol = new(0.90f, 0.22f, 0.20f, 0.95f);
    private static readonly Color ReadinessGoodCol = new(0.26f, 0.74f, 0.38f, 0.95f);
    private static readonly Color ReadinessWarnCol = new(0.92f, 0.68f, 0.18f, 0.95f);
    private static readonly Color ReadinessBadCol = new(0.88f, 0.24f, 0.22f, 0.95f);
    private static readonly Color ParatroopDzCol = new(0.18f, 0.76f, 0.62f, 0.94f);
    private static readonly Color ReconCol = new(0.16f, 0.78f, 0.68f, 0.96f);
    private static readonly Color BrassCol = new(0.90f, 0.72f, 0.28f, 0.96f);

    public void DrawAirfields(
        Control canvas,
        Font font,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        KneeboardAirfieldEntry[] airfields,
        IReadOnlyDictionary<string, OnlineBriefingAirfield>? onlineBriefingById,
        IReadOnlyDictionary<string, OnlineLogisticsAirfield>? onlineLogisticsById,
        string playerCoalition,
        in KneeboardPalette pal,
        bool largeMap)
    {
        if (!vp.HasLayer(NavMapLayers.Airfields) || airfields.Length == 0) return;

        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        double half = vp.ActiveHalfExtentMeters;
        Color defaultRunway = ToColor(pal.AirfieldRunway);
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color casingCol = ToColor(pal.AirfieldRunwayCasing);
        Color bg = ToColor(pal.ChartBackground);
        bg.A = 0.80f;

        int maxShown = largeMap ? 44 : 14;
        int shown = 0;

        for (int i = 0; i < airfields.Length && shown < maxShown; i++)
        {
            ref readonly KneeboardAirfieldEntry af = ref airfields[i];
            if (half > (largeMap ? 220_000.0 : 120_000.0) && af.Tier >= 2 && !af.IsDefault) continue;
            if (!vp.ProjectWorldToUv(af.EastM, af.NorthM, af.LatDeg, af.LonDeg, aspect, out double u, out double v, out _))
                continue;
            if (u < 0.02 || u > 0.98 || v < 0.02 || v > 0.98) continue;

            Vector2 p = UvToScreen(chartRect, u, v);
            double rad = af.HeadingDeg * Math.PI / 180.0;
            float halfPx = Math.Clamp((float)(af.LengthMeters * 0.5 / (2.0 * half) * chartRect.Size.Y), 6.0f, 16.0f);
            Vector2 halfVec = new Vector2((float)Math.Sin(rad), (float)-Math.Cos(rad)) * halfPx;

            // Check Online Operation coalition & logistics match if active.
            Color rwyCol = defaultRunway;
            NavPictogramKind symKind = NavPictogramKind.AirfieldFriendly;
            string detail = string.Create(CultureInfo.InvariantCulture, $"RWY {af.HeadingDeg:000}° · {af.LengthMeters:0} m");
            OnlineLogisticsAirfield? logAf = null;
            bool isFriendlyOnline = true;

            if (onlineBriefingById is { Count: > 0 })
            {
                foreach (OnlineBriefingAirfield baf in onlineBriefingById.Values)
                {
                    if (Math.Abs(baf.Lat - af.LatDeg) < 0.02 && Math.Abs(baf.Lon - af.LonDeg) < 0.03)
                    {
                        isFriendlyOnline = string.IsNullOrEmpty(playerCoalition)
                            || string.Equals(baf.Coalition, playerCoalition, StringComparison.OrdinalIgnoreCase);
                        rwyCol = isFriendlyOnline ? friendlyCol : enemyCol;
                        symKind = isFriendlyOnline ? NavPictogramKind.AirfieldFriendly : NavPictogramKind.AirfieldEnemy;
                        string tierStr = baf.Tier == AirfieldTier.Strategic ? "S" : (baf.Tier == AirfieldTier.Tactical ? "T" : "F");
                        detail = string.Create(CultureInfo.InvariantCulture, $"[{tierStr}] {baf.Coalition} · RWY {af.HeadingDeg:000}°");
                        if (isFriendlyOnline && onlineLogisticsById is not null
                            && onlineLogisticsById.TryGetValue(baf.AirfieldId, out OnlineLogisticsAirfield la))
                        {
                            logAf = la;
                            detail += string.Create(CultureInfo.InvariantCulture, $" · {la.ReadinessPercent}%");
                        }

                        // Draw Air Spawn Gate vector if present on Large Map.
                        if (largeMap && baf.HasAirSpawnGate && isFriendlyOnline
                            && vp.ProjectWorldToUv(0, 0, baf.AirGateLat, baf.AirGateLon, aspect, out double gu, out double gv, out _))
                        {
                            Vector2 gp = UvToScreen(chartRect, gu, gv);
                            DrawDashedLine(canvas, p, gp, BrassCol, 1.2f, 5.0f, 4.0f);
                            canvas.DrawArc(gp, 5.5f, 0.0f, Mathf.Tau, 16, BrassCol, 1.5f, antialiased: true);
                            canvas.DrawCircle(gp, 2.0f, BrassCol);
                            RegisterHit(gp, 10.0f, NavPictogramKind.AirSpawnGate,
                                $"Air Gate ({af.ShortLabel})",
                                string.Create(CultureInfo.InvariantCulture, $"{baf.AirGateAltitudeM:0} m · HDG {baf.AirGateHeadingDeg:000}°"),
                                0, 0, baf.AirGateLat, baf.AirGateLon, priority: 4);
                        }
                        break;
                    }
                }
            }

            Vector2 a = p - halfVec;
            Vector2 b = p + halfVec;
            canvas.DrawArc(p, halfPx + 2.5f, 0.0f, Mathf.Tau, 20, new Color(rwyCol.R, rwyCol.G, rwyCol.B, 0.40f), 1.1f, antialiased: true);
            canvas.DrawLine(a, b, casingCol, 4.8f, antialiased: true);
            canvas.DrawLine(a, b, rwyCol, 2.5f, antialiased: true);

            // Friendly airfield readiness / damaged pad / resupply badges.
            if (logAf is { } laf)
            {
                const float barW = 20.0f, barH = 3.2f;
                float bx = p.X - barW * 0.5f, by = p.Y + halfPx + 4.0f;
                Color rc = laf.ReadinessPercent >= 70 ? ReadinessGoodCol : (laf.ReadinessPercent >= 30 ? ReadinessWarnCol : ReadinessBadCol);
                canvas.DrawRect(new Rect2(bx - 1, by - 1, barW + 2, barH + 2), casingCol);
                canvas.DrawRect(new Rect2(bx, by, barW * (laf.ReadinessPercent / 100.0f), barH), rc);

                if (laf.ClosedPadCount > 0)
                {
                    Vector2 wc = p + new Vector2(halfPx + 5.0f, -6.0f);
                    DrawWarnTriangle(canvas, wc, ReadinessBadCol, casingCol);
                    RegisterHit(wc, 9.0f, NavPictogramKind.ClosedPadWarning, af.ShortLabel,
                        string.Create(CultureInfo.InvariantCulture, $"{laf.ClosedPadCount}/{laf.TotalPadCount} pads damaged"),
                        af.EastM, af.NorthM, af.LatDeg, af.LonDeg, priority: 6);
                }

                if (laf.NeedsResupply)
                {
                    Vector2 sc = p + new Vector2(-halfPx - 5.0f, -6.0f);
                    DrawResupplyDiamond(canvas, sc, SupplyConvoyCol, casingCol);
                    RegisterHit(sc, 9.0f, NavPictogramKind.ResupplyNeeded, af.ShortLabel,
                        string.Create(CultureInfo.InvariantCulture, $"{laf.ReadinessPercent}% readiness"),
                        af.EastM, af.NorthM, af.LatDeg, af.LonDeg, priority: 6);
                }
            }

            TryDrawDeclutteredLabel(canvas, font, chartRect, p, af.ShortLabel, largeMap ? 10 : 9, rwyCol, bg, offsetY: -(halfPx + 4.0f));
            RegisterHit(p, 13.0f, symKind, af.ShortLabel, detail, af.EastM, af.NorthM, af.LatDeg, af.LonDeg, priority: 5);
            shown++;
        }
    }

    public void DrawOnlineOverlays(
        Control canvas,
        Font font,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        IReadOnlyList<OnlineFrontlineSector>? sectors,
        IReadOnlyList<OnlineStaticTargetStatus>? targets,
        IReadOnlyList<OnlineDynamicTaskSlot>? tasks,
        IReadOnlyList<OnlineGciSectorAlert>? gciAlerts,
        OnlineLogisticsStatePacket? logistics,
        string playerCoalition,
        in KneeboardPalette pal,
        bool largeMap)
    {
        if (!vp.HasLayer(NavMapLayers.Tactical) || !vp.UseGlobeGeodetic) return;

        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        double half = vp.ActiveHalfExtentMeters;
        float pxPerMeter = chartRect.Size.Y / (float)(2.0 * half);
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color contestedCol = ToColor(pal.BomberColor);
        Color outline = ToColor(pal.PlayerOutline);
        Color bg = ToColor(pal.ChartBackground);
        bg.A = 0.84f;

        // 1. Frontline sectors WITH CLEAR LABELS (fixes missing Prokhorovka / Oboyan / Belgorod labels!).
        if (sectors is { Count: > 0 })
        {
            for (int i = 0; i < sectors.Count; i++)
            {
                OnlineFrontlineSector s = sectors[i];
                vp.ProjectWorldToUv(0, 0, s.Lat, s.Lon, aspect, out double u, out double v, out _);
                Vector2 p = UvToScreen(chartRect, u, v);
                float r = Math.Clamp((float)(s.RadiusKm * 1000.0) * pxPerMeter, 12.0f, chartRect.Size.Y * 0.48f);
                if (p.X + r < chartRect.Position.X || p.X - r > chartRect.End.X
                    || p.Y + r < chartRect.Position.Y || p.Y - r > chartRect.End.Y)
                    continue;

                bool isFriendly = playerCoalition.Length > 0
                    && string.Equals(s.OwnerCoalition, playerCoalition, StringComparison.OrdinalIgnoreCase);
                Color col = string.IsNullOrEmpty(s.OwnerCoalition) ? contestedCol : (isFriendly ? friendlyCol : enemyCol);

                DrawClippedFilledDiscOutline(canvas, chartRect, p, r, col, s.Contested ? contestedCol : null);

                if (chartRect.HasPoint(p))
                {
                    string secLabel = ShortenSectorName(s.Name, largeMap);
                    Color badgeCol = s.Contested ? contestedCol : col;
                    DrawSectorNameBanner(canvas, font, chartRect, p, secLabel, badgeCol, bg, largeMap);
                    string stateStr = s.Contested ? "Contested" : (string.IsNullOrEmpty(s.OwnerCoalition) ? "Neutral" : s.OwnerCoalition);
                    RegisterHit(p, Math.Clamp(r * 0.55f, 14.0f, 32.0f), NavPictogramKind.FrontlineSector,
                        s.Name, stateStr, 0, 0, s.Lat, s.Lon, priority: 4);
                }
            }
        }

        // 2. Logistics supply corridors.
        if (logistics is { Links.Count: > 0 })
        {
            double nowMs = Time.GetTicksMsec();
            for (int i = 0; i < logistics.Links.Count; i++)
            {
                OnlineLogisticsLinkState l = logistics.Links[i];
                vp.ProjectWorldToUv(0, 0, l.FromLat, l.FromLon, aspect, out double u0, out double v0, out _);
                vp.ProjectWorldToUv(0, 0, l.ToLat, l.ToLon, aspect, out double u1, out double v1, out _);
                if (!TryClipSegment(UvToScreen(chartRect, u0, v0), UvToScreen(chartRect, u1, v1), chartRect, out Vector2 a, out Vector2 b))
                    continue;

                bool isEnemy = playerCoalition.Length > 0 && !string.IsNullOrWhiteSpace(l.Coalition)
                    && !string.Equals(l.Coalition, playerCoalition, StringComparison.OrdinalIgnoreCase);
                float alpha = isEnemy ? 0.58f : 1.0f;

                Color col = l.Status switch
                {
                    LogisticsLinkStatus.ConvoyEnRoute => SupplyConvoyCol,
                    LogisticsLinkStatus.DepotDamaged => SupplyDepotDmgCol,
                    LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut => SupplyCutCol,
                    _ => SupplyIntactCol,
                };
                col.A *= alpha;

                if (l.Status is LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut or LogisticsLinkStatus.DepotDamaged
                    || l.CorridorKind == LogisticsCorridorKind.Sea)
                    DrawDashedLine(canvas, a, b, col, 1.7f, 6.0f, 4.0f);
                else
                    canvas.DrawLine(a, b, col, 1.8f, antialiased: true);

                Vector2 mid = (a + b) * 0.5f;
                if (l.Status == LogisticsLinkStatus.ConvoyEnRoute)
                {
                    float phase = (float)((nowMs * 0.00022 + i * 0.27) % 1.0);
                    DrawSmallChevron(canvas, a.Lerp(b, phase), b - a, col, outline);
                }
                else if (l.Status is LogisticsLinkStatus.BridgeCut or LogisticsLinkStatus.RailCut)
                {
                    canvas.DrawLine(mid + new Vector2(-4, -4), mid + new Vector2(4, 4), col, 2.0f);
                    canvas.DrawLine(mid + new Vector2(-4, 4), mid + new Vector2(4, -4), col, 2.0f);
                }

                RegisterHit(mid, 12.0f, NavPictogramKind.SupplyCorridor,
                    $"{l.CorridorKind} Corridor ({l.Coalition})",
                    $"{l.Status} · {l.ThroughputPercent}%",
                    0, 0, 0.5 * (l.FromLat + l.ToLat), 0.5 * (l.FromLon + l.ToLon), priority: 3);
            }
        }

        // 3. Paratroop drop zones & active chutes.
        if (logistics is { Sectors.Count: > 0 } && sectors is { Count: > 0 })
        {
            for (int i = 0; i < logistics.Sectors.Count; i++)
            {
                OnlineLogisticsSectorState ls = logistics.Sectors[i];
                if (!ls.ParatroopDroppable && ls.ActiveChuteCount == 0) continue;
                for (int s = 0; s < sectors.Count; s++)
                {
                    if (!string.Equals(sectors[s].Id, ls.SectorId, StringComparison.OrdinalIgnoreCase)) continue;
                    vp.ProjectWorldToUv(0, 0, sectors[s].Lat, sectors[s].Lon, aspect, out double u, out double v, out _);
                    Vector2 p = UvToScreen(chartRect, u, v);
                    if (!chartRect.HasPoint(p)) break;

                    DrawParachuteIcon(canvas, p + new Vector2(0, -14.0f), 5.5f, ParatroopDzCol, outline);
                    RegisterHit(p + new Vector2(0, -14.0f), 11.0f, NavPictogramKind.ParatroopDropZone,
                        sectors[s].Name, ls.ActiveChuteCount > 0 ? $"{ls.ActiveChuteCount} chutes" : "Drop Zone Ready",
                        0, 0, sectors[s].Lat, sectors[s].Lon, priority: 6);
                    break;
                }
            }
        }

        // 4. Dynamic coalition tasks & recon-revealed pinpoints.
        if (tasks is { Count: > 0 })
        {
            for (int i = 0; i < tasks.Count; i++)
            {
                OnlineDynamicTaskSlot t = tasks[i];
                if ((OnlineTaskStatus)t.Status != OnlineTaskStatus.Active && !t.RevealedByRecon) continue;
                vp.ProjectWorldToUv(0, 0, t.Lat, t.Lon, aspect, out double u, out double v, out _);
                Vector2 p = UvToScreen(chartRect, u, v);
                if (!chartRect.HasPoint(p)) continue;

                float r = Math.Clamp((float)Math.Max(800.0, t.RadiusM) * pxPerMeter, 9.0f, chartRect.Size.Y * 0.30f);
                Color col = t.RevealedByRecon ? ReconCol : BrassCol;
                DrawDashedClippedCircle(canvas, chartRect, p, r, col, t.RevealedByRecon ? 1.8f : 1.3f, 18);
                if (t.RevealedByRecon)
                {
                    canvas.DrawArc(p, 5.0f, 0.0f, Mathf.Tau, 14, ReconCol, 1.5f, antialiased: true);
                    canvas.DrawLine(p + new Vector2(-7, 0), p + new Vector2(7, 0), ReconCol, 1.2f);
                    canvas.DrawLine(p + new Vector2(0, -7), p + new Vector2(0, 7), ReconCol, 1.2f);
                }

                string title = LocalizationService.Catalog.ContainsKey(t.TitleKey) ? LocalizationService.Tr(t.TitleKey) : t.TitleKey;
                RegisterHit(p, MathF.Max(12.0f, MathF.Min(r, 22.0f)),
                    t.RevealedByRecon ? NavPictogramKind.ReconConfirmed : NavPictogramKind.DynamicTaskZone,
                    title, string.Create(CultureInfo.InvariantCulture, $"{t.ProgressPercent}%"),
                    0, 0, t.Lat, t.Lon, priority: 6);
            }
        }

        // 5. Coarse fading GCI / Controller alerts + grease-pencil reported zone + subtle fading bearing ray.
        if (gciAlerts is { Count: > 0 })
        {
            float pulse = 0.72f + 0.28f * MathF.Sin((float)(Time.GetTicksMsec() * 0.005));
            vp.ProjectWorldToUv(vp.PlayerEastM, vp.PlayerNorthM, vp.PlayerLatDeg, vp.PlayerLonDeg, aspect, out double pu, out double pv, out _);
            Vector2 playerPt = UvToScreen(chartRect, pu, pv);

            for (int i = 0; i < gciAlerts.Count; i++)
            {
                OnlineGciSectorAlert a = gciAlerts[i];
                float alpha = (float)a.Intensity01;
                if (alpha <= 0.02f) continue;

                bool radarLost = a.Kind == OnlineGciCalloutKind.RadarLost;
                Color col = radarLost ? enemyCol : contestedCol;
                double plotLat = a.HasReportedPoint ? a.ReportedLat : a.SectorLat;
                double plotLon = a.HasReportedPoint ? a.ReportedLon : a.SectorLon;
                vp.ProjectWorldToUv(0, 0, plotLat, plotLon, aspect, out double u, out double v, out _);
                Vector2 p = UvToScreen(chartRect, u, v);

                float radiusKm = a.HasReportedPoint ? 8.5f : (float)Math.Clamp(a.SectorRadiusKm, 12.0, 35.0);
                float r = Math.Clamp(radiusKm * 1000.0f * pxPerMeter, 13.0f, chartRect.Size.Y * 0.36f);

                // Draw fading dashed bearing ray from player to newest active vector alert (authentic WW2 plot).
                if (!radarLost && i == gciAlerts.Count - 1)
                {
                    if (TryClipSegment(playerPt, p, chartRect, out Vector2 ra, out Vector2 rb))
                        DrawDashedLine(canvas, ra, rb, new Color(col.R, col.G, col.B, 0.55f * alpha), 1.4f, 6.0f, 5.0f);
                }

                if (chartRect.Grow(r).HasPoint(p))
                {
                    DrawDashedClippedCircle(canvas, chartRect, p, r, new Color(col.R, col.G, col.B, 0.90f * alpha * pulse), 2.0f, 20);
                    string tag = radarLost
                        ? LocalizationService.Tr("online.gci.radar_lost_badge")
                        : string.Create(CultureInfo.InvariantCulture, $"GCI {a.BearingDeg:000}° · {a.RangeKm} km");
                    TryDrawDeclutteredLabel(canvas, font, chartRect, p, tag, 9, new Color(col.R, col.G, col.B, MathF.Min(1.0f, alpha * 1.25f)), bg, offsetY: -r - 2.0f);
                    RegisterHit(p, MathF.Max(14.0f, MathF.Min(r, 28.0f)),
                        radarLost ? NavPictogramKind.RadarLostZone : NavPictogramKind.GciRadarAlert,
                        a.SectorName,
                        radarLost ? LocalizationService.Tr("online.gci.radar_lost_badge")
                            : string.Create(CultureInfo.InvariantCulture, $"FLY {a.BearingDeg:000}° · {a.RangeKm} km · {OnlineRadioGuidanceFormatter.AngelsToRoundedMeters(a.AltitudeAngels)} m"),
                        0, 0, plotLat, plotLon, priority: 8);
                }
                else if (!radarLost && i == gciAlerts.Count - 1)
                {
                    // Off-chart edge pointer chevron so compact map NEVER loses sight of active radio target!
                    if (vp.TryComputeOffscreenPointer(0, 0, plotLat, plotLon, aspect, out NavOffscreenPointer edge))
                    {
                        DrawOffscreenEdgeBadge(canvas, font, chartRect, edge, ShortenSectorName(a.SectorName, false), col, bg);
                    }
                }
            }
        }

        // 6. Static strike targets with kind-specific icons & health bars.
        if (targets is { Count: > 0 })
        {
            for (int i = 0; i < targets.Count; i++)
            {
                OnlineStaticTargetStatus t = targets[i];
                if (!vp.ProjectWorldToUv(0, 0, t.Lat, t.Lon, aspect, out double u, out double v, out _)) continue;
                Vector2 p = UvToScreen(chartRect, u, v);
                if (!chartRect.HasPoint(p)) continue;

                if (t.Destroyed)
                {
                    Color dim = ToColor(pal.CityDot);
                    canvas.DrawLine(p + new Vector2(-3.5f, -3.5f), p + new Vector2(3.5f, 3.5f), dim, 1.5f);
                    canvas.DrawLine(p + new Vector2(-3.5f, 3.5f), p + new Vector2(3.5f, -3.5f), dim, 1.5f);
                    continue;
                }

                bool isFriendly = playerCoalition.Length > 0
                    && string.Equals(t.OwnerCoalition, playerCoalition, StringComparison.OrdinalIgnoreCase);
                Color col = isFriendly ? friendlyCol : ToColor(pal.StrikeTargetColor);
                DrawStrikeTargetIcon(canvas, p, t.Kind, col, outline);

                float frac = t.HealthPercent / 100.0f;
                canvas.DrawRect(new Rect2(p.X - 6.0f, p.Y + 6.5f, 12.0f, 2.5f), outline);
                canvas.DrawRect(new Rect2(p.X - 6.0f, p.Y + 6.5f, 12.0f * frac, 2.5f), col);

                if (largeMap && half <= 170_000.0)
                    TryDrawDeclutteredLabel(canvas, font, chartRect, p, t.Name, 9, col, bg, offsetY: -8.0f);

                RegisterHit(p, 12.0f, NavPictogramKind.StrikeTarget,
                    t.Name, string.Create(CultureInfo.InvariantCulture, $"{t.Kind} · {t.OwnerCoalition} · {t.HealthPercent}%"),
                    0, 0, t.Lat, t.Lon, priority: 7);
            }
        }
    }

    public void DrawEntitiesAndPlayer(
        Control canvas,
        Rect2 chartRect,
        NavigationChartViewportModel vp,
        ReadOnlySpan<KneeboardEntityInput> entities,
        in KneeboardPalette pal)
    {
        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        Color outline = ToColor(pal.PlayerOutline);
        Color friendlyCol = ToColor(pal.FriendlyColor);
        Color enemyCol = ToColor(pal.EnemyColor);
        Color bomberCol = ToColor(pal.BomberColor);
        Color strikeCol = ToColor(pal.StrikeTargetColor);

        // 1. Single-player tactical entities.
        if (vp.HasLayer(NavMapLayers.Tactical))
        {
            for (int i = 0; i < entities.Length; i++)
            {
                ref readonly KneeboardEntityInput e = ref entities[i];
                if (!e.Alive) continue;
                if (!vp.ProjectWorldToUv(e.EastM, e.NorthM, e.LatDeg, e.LonDeg, aspect, out double u, out double v, out _))
                    continue;
                Vector2 p = UvToScreen(chartRect, u, v);
                if (!chartRect.HasPoint(p)) continue;

                switch (e.Kind)
                {
                    case KneeboardEntityKind.FriendlyWingman:
                        DrawHeadingChevron(canvas, p, e.HeadingDeg, 5.8f, friendlyCol, outline);
                        RegisterHit(p, 10.0f, NavPictogramKind.FriendlyWingman, "Wingman",
                            string.Create(CultureInfo.InvariantCulture, $"HDG {e.HeadingDeg:000}°"),
                            e.EastM, e.NorthM, e.LatDeg, e.LonDeg, priority: 6);
                        break;
                    case KneeboardEntityKind.Bomber:
                        DrawBomberDiamond(canvas, p, e.HeadingDeg, bomberCol, outline);
                        RegisterHit(p, 10.0f, NavPictogramKind.BomberFormation, "Bomber",
                            string.Create(CultureInfo.InvariantCulture, $"HDG {e.HeadingDeg:000}°"),
                            e.EastM, e.NorthM, e.LatDeg, e.LonDeg, priority: 7);
                        break;
                    case KneeboardEntityKind.EnemyFighter:
                        DrawHeadingChevron(canvas, p, e.HeadingDeg, 6.2f, enemyCol, outline);
                        RegisterHit(p, 10.0f, NavPictogramKind.EnemyFighter, "Hostile Fighter",
                            string.Create(CultureInfo.InvariantCulture, $"HDG {e.HeadingDeg:000}°"),
                            e.EastM, e.NorthM, e.LatDeg, e.LonDeg, priority: 7);
                        break;
                    default:
                        DrawStrikeTargetIcon(canvas, p, StaticTargetKind.StrategicFacility, strikeCol, outline);
                        RegisterHit(p, 11.0f, NavPictogramKind.StrikeTarget, "Mission Target", string.Empty,
                            e.EastM, e.NorthM, e.LatDeg, e.LonDeg, priority: 7);
                        break;
                }
            }
        }

        // 2. Ownship breadcrumb flight trail.
        int trailN = vp.TrailCount;
        if (trailN >= 2)
        {
            Color trailCol = ToColor(pal.HeadingVector);
            trailCol.A = 0.50f;
            Vector2 prev = Vector2.Zero;
            bool hasPrev = false;
            for (int i = 0; i < trailN; i++)
            {
                NavTrailSample s = vp.GetTrailSample(i);
                vp.ProjectWorldToUv(s.EastM, s.NorthM, s.LatDeg, s.LonDeg, aspect, out double tu, out double tv, out _);
                Vector2 cur = UvToScreen(chartRect, tu, tv);
                if (hasPrev && TryClipSegment(prev, cur, chartRect, out Vector2 ca, out Vector2 cb))
                    canvas.DrawLine(ca, cb, trailCol, 1.4f, antialiased: true);
                prev = cur;
                hasPrev = true;
            }
        }

        // 3. Player aircraft silhouette + dashed heading ray.
        if (vp.ProjectWorldToUv(vp.PlayerEastM, vp.PlayerNorthM, vp.PlayerLatDeg, vp.PlayerLonDeg, aspect, out double pu, out double pv, out _))
        {
            Vector2 p = UvToScreen(chartRect, pu, pv);
            if (chartRect.HasPoint(p))
            {
                double rad = vp.PlayerHeadingDeg * Math.PI / 180.0;
                Vector2 fwd = new((float)Math.Sin(rad), (float)-Math.Cos(rad));
                Vector2 right = new(-fwd.Y, fwd.X);
                Vector2 rayEnd = p + fwd * MathF.Min(chartRect.Size.Y * 0.34f, 150.0f);
                if (TryClipSegment(p + fwd * 12.0f, rayEnd, chartRect, out Vector2 ra, out Vector2 rb))
                    DrawDashedLine(canvas, ra, rb, ToColor(pal.HeadingVector), 1.6f, 7.0f, 5.0f);

                Color sym = ToColor(pal.PlayerSymbol);
                Vector2 nose = p + fwd * 10.0f, tail = p - fwd * 8.5f;
                Vector2 wc = p + fwd * 1.2f;
                Vector2 wl = wc - right * 10.0f - fwd * 1.2f, wr = wc + right * 10.0f - fwd * 1.2f;
                Vector2 tc = p - fwd * 6.4f, tl = tc - right * 4.5f, tr = tc + right * 4.5f;

                canvas.DrawLine(tail, nose, outline, 4.6f, antialiased: true);
                canvas.DrawLine(wl, wr, outline, 4.6f, antialiased: true);
                canvas.DrawLine(tl, tr, outline, 3.6f, antialiased: true);
                canvas.DrawLine(tail, nose, sym, 2.3f, antialiased: true);
                _polyScratch[0] = wc + fwd * 1.5f;
                _polyScratch[1] = wr;
                _polyScratch[2] = wc - fwd * 1.8f;
                _polyScratch[3] = wl;
                canvas.DrawColoredPolygon(_polyScratch, sym);
                canvas.DrawLine(tl, tr, sym, 1.9f, antialiased: true);

                RegisterHit(p, 13.0f, NavPictogramKind.Ownship, "Your Aircraft",
                    string.Create(CultureInfo.InvariantCulture, $"HDG {vp.PlayerHeadingDeg:000}° · {vp.PlayerSpeedMs * 3.6:0} km/h"),
                    vp.PlayerEastM, vp.PlayerNorthM, vp.PlayerLatDeg, vp.PlayerLonDeg, priority: 9);
            }
        }
    }

    public void DrawNavigationRuler(
        Control canvas, Font font, Rect2 chartRect, NavigationChartViewportModel vp,
        in NavRulerMeasurement ruler, in KneeboardPalette pal)
    {
        if (!ruler.Active) return;
        double aspect = chartRect.Size.X / Math.Max(1.0, chartRect.Size.Y);
        vp.ProjectWorldToUv(ruler.StartEastM, ruler.StartNorthM, ruler.StartLatDeg, ruler.StartLonDeg, aspect, out double u0, out double v0, out _);
        vp.ProjectWorldToUv(ruler.EndEastM, ruler.EndNorthM, ruler.EndLatDeg, ruler.EndLonDeg, aspect, out double u1, out double v1, out _);
        Vector2 a = UvToScreen(chartRect, u0, v0);
        Vector2 b = UvToScreen(chartRect, u1, v1);

        Color outline = ToColor(pal.PlayerOutline);
        if (TryClipSegment(a, b, chartRect, out Vector2 ca, out Vector2 cb))
        {
            canvas.DrawLine(ca, cb, outline, 4.0f, antialiased: true);
            canvas.DrawLine(ca, cb, BrassCol, 2.2f, antialiased: true);
        }

        if (chartRect.HasPoint(a)) { canvas.DrawCircle(a, 5.0f, outline); canvas.DrawCircle(a, 3.2f, BrassCol); }
        if (chartRect.HasPoint(b)) { canvas.DrawCircle(b, 5.0f, outline); canvas.DrawCircle(b, 3.2f, BrassCol); }

        Vector2 mid = (a + b) * 0.5f;
        if (chartRect.HasPoint(mid))
        {
            string eteStr = FormatEte(ruler.EteSeconds);
            string label = eteStr.Length > 0
                ? string.Create(CultureInfo.InvariantCulture, $"BRG {ruler.BearingDeg:000}° / {ruler.ReciprocalDeg:000}° · {ruler.DistanceKm:0.1} km · ETE {eteStr}")
                : string.Create(CultureInfo.InvariantCulture, $"BRG {ruler.BearingDeg:000}° / {ruler.ReciprocalDeg:000}° · {ruler.DistanceKm:0.1} km");
            float w = font.GetStringSize(label, HorizontalAlignment.Left, -1.0f, 11).X + 14.0f;
            float x = Math.Clamp(mid.X - w * 0.5f, chartRect.Position.X + 6.0f, chartRect.End.X - w - 6.0f);
            float y = Math.Clamp(mid.Y - 22.0f, chartRect.Position.Y + 6.0f, chartRect.End.Y - 24.0f);
            canvas.DrawRect(new Rect2(x, y, w, 20.0f), new Color(0.06f, 0.08f, 0.10f, 0.92f));
            canvas.DrawRect(new Rect2(x, y, w, 20.0f), BrassCol, filled: false, width: 1.2f);
            canvas.DrawString(font, new Vector2(x + 7.0f, y + 14.0f), label, HorizontalAlignment.Left, w - 10.0f, 11, BrassCol);
        }
    }

    public void DrawWindBarbWidget(
        Control canvas, Font font, Rect2 chartRect, in KneeboardWindBarb wind, in KneeboardPalette pal, string calmLabel)
    {
        const float boxW = 54.0f, boxH = 54.0f;
        float x = chartRect.End.X - boxW - 6.0f;
        float y = chartRect.Position.Y + 6.0f;
        Color boxBg = ToColor(pal.ChartBackground); boxBg.A = 0.88f;
        Color barbCol = ToColor(pal.WindBarb);
        canvas.DrawRect(new Rect2(x, y, boxW, boxH), boxBg);
        canvas.DrawRect(new Rect2(x + 0.5f, y + 0.5f, boxW - 1.0f, boxH - 1.0f), ToColor(pal.InnerRule), filled: false, width: 1.0f);

        Vector2 origin = new(x + boxW * 0.5f, y + 22.0f);
        if (wind.IsCalm)
        {
            canvas.DrawArc(origin, 5.5f, 0, Mathf.Tau, 16, barbCol, 1.3f, antialiased: true);
            canvas.DrawCircle(origin, 1.6f, barbCol);
            canvas.DrawString(font, new Vector2(x, y + 48.0f), calmLabel, HorizontalAlignment.Center, boxW, 9, ToColor(pal.WindText));
        }
        else
        {
            Vector2 shaft = new((float)wind.ShaftDirX, (float)wind.ShaftDirY);
            Vector2 perp = new(-shaft.Y, shaft.X);
            const float shaftLen = 17.0f;
            canvas.DrawCircle(origin, 2.2f, barbCol);
            canvas.DrawLine(origin, origin + shaft * shaftLen, barbCol, 1.5f, antialiased: true);
            float cursor = shaftLen;
            for (int p = 0; p < wind.PennantCount && cursor > 5.0f; p++)
            {
                _pennantScratch[0] = origin + shaft * cursor;
                _pennantScratch[1] = origin + shaft * (cursor - 4.0f);
                _pennantScratch[2] = origin + shaft * (cursor - 2.0f) + perp * 7.5f;
                canvas.DrawColoredPolygon(_pennantScratch, barbCol);
                cursor -= 5.0f;
            }
            for (int f = 0; f < wind.FullFeatherCount && cursor > 3.5f; f++)
            {
                canvas.DrawLine(origin + shaft * cursor, origin + shaft * (cursor + 1.4f) + perp * 7.5f, barbCol, 1.3f, antialiased: true);
                cursor -= 3.2f;
            }
            if (wind.HalfFeatherCount > 0 && cursor > 2.5f)
                canvas.DrawLine(origin + shaft * cursor, origin + shaft * (cursor + 0.8f) + perp * 4.2f, barbCol, 1.2f, antialiased: true);

            string txt = string.Create(CultureInfo.InvariantCulture, $"{(int)Math.Round(wind.FromHeadingDeg) % 360:000}°/{(int)Math.Round(wind.SpeedKnots)}kt");
            canvas.DrawString(font, new Vector2(x, y + 48.0f), txt, HorizontalAlignment.Center, boxW, 8, ToColor(pal.WindText));
        }

        RegisterHit(new Vector2(x + boxW * 0.5f, y + boxH * 0.5f), 26.0f, NavPictogramKind.WindBarb,
            "Wind", wind.IsCalm ? calmLabel : string.Create(CultureInfo.InvariantCulture, $"From {wind.FromHeadingDeg:000}° · {wind.SpeedKnots:0} kt"),
            0, 0, 0, 0, priority: 1);
    }

    /// <summary>Draws a crisp miniature vector preview of any <see cref="NavPictogramKind"/> for the Legend &amp; Tooltips.</summary>
    public void DrawPictogramSwatch(Control canvas, Vector2 c, NavPictogramKind kind, in KneeboardPalette pal)
    {
        Color ink = ToColor(pal.HeaderText);
        Color friendly = ToColor(pal.FriendlyColor);
        Color enemy = ToColor(pal.EnemyColor);
        Color bomber = ToColor(pal.BomberColor);
        Color strike = ToColor(pal.StrikeTargetColor);
        Color outline = new(0.06f, 0.08f, 0.10f, 0.95f);

        switch (kind)
        {
            case NavPictogramKind.Ownship:
                canvas.DrawLine(c + new Vector2(0, 6), c + new Vector2(0, -7), ink, 2.2f);
                canvas.DrawLine(c + new Vector2(-7, 0), c + new Vector2(7, 0), ink, 2.4f);
                canvas.DrawLine(c + new Vector2(-3.5f, 5), c + new Vector2(3.5f, 5), ink, 1.8f);
                break;
            case NavPictogramKind.HeadingVector:
                DrawDashedLine(canvas, c + new Vector2(-9, 3), c + new Vector2(9, -4), ToColor(pal.HeadingVector), 2.0f, 4.0f, 3.0f);
                break;
            case NavPictogramKind.FlightTrail:
                canvas.DrawLine(c + new Vector2(-9, 5), c + new Vector2(-2, 1), ToColor(pal.HeadingVector), 1.6f);
                canvas.DrawLine(c + new Vector2(-2, 1), c + new Vector2(9, -5), ToColor(pal.HeadingVector), 1.6f);
                break;
            case NavPictogramKind.WindBarb:
                canvas.DrawCircle(c + new Vector2(-5, 3), 2.2f, BrassCol);
                canvas.DrawLine(c + new Vector2(-5, 3), c + new Vector2(7, -4), BrassCol, 1.6f);
                canvas.DrawLine(c + new Vector2(7, -4), c + new Vector2(4, -9), BrassCol, 1.4f);
                canvas.DrawLine(c + new Vector2(3, -1.7f), c + new Vector2(0.5f, -6.5f), BrassCol, 1.4f);
                break;
            case NavPictogramKind.SpotHeight:
                _triScratch[0] = c + new Vector2(0, -6); _triScratch[1] = c + new Vector2(6, 5); _triScratch[2] = c + new Vector2(-6, 5);
                canvas.DrawColoredPolygon(_triScratch, BrassCol);
                break;
            case NavPictogramKind.ContourLines:
                canvas.DrawArc(c + new Vector2(0, 6), 10.0f, -2.5f, -0.6f, 10, new Color(0.76f, 0.62f, 0.42f), 1.6f);
                canvas.DrawArc(c + new Vector2(0, 6), 6.0f, -2.5f, -0.6f, 10, new Color(0.76f, 0.62f, 0.42f), 1.1f);
                break;
            case NavPictogramKind.CapitalCity:
                canvas.DrawArc(c, 5.5f, 0, Mathf.Tau, 16, ink, 1.8f); canvas.DrawCircle(c, 2.3f, ink);
                break;
            case NavPictogramKind.TownSettlement:
                canvas.DrawArc(c, 4.0f, 0, Mathf.Tau, 14, ink, 1.4f);
                break;
            case NavPictogramKind.Landmark:
                _polyScratch[0] = c + new Vector2(0, -5); _polyScratch[1] = c + new Vector2(5, 0);
                _polyScratch[2] = c + new Vector2(0, 5); _polyScratch[3] = c + new Vector2(-5, 0);
                canvas.DrawColoredPolygon(_polyScratch, BrassCol);
                break;
            case NavPictogramKind.MaritimePort:
                DrawAnchorIcon(canvas, c, 5.2f, new Color(0.42f, 0.74f, 0.98f), outline);
                break;
            case NavPictogramKind.Dam:
                canvas.DrawLine(c + new Vector2(-7, 0), c + new Vector2(7, 0), new Color(0.36f, 0.80f, 0.86f), 2.8f);
                canvas.DrawLine(c + new Vector2(-4, -4), c + new Vector2(-4, 4), new Color(0.36f, 0.80f, 0.86f), 1.5f);
                canvas.DrawLine(c + new Vector2(4, -4), c + new Vector2(4, 4), new Color(0.36f, 0.80f, 0.86f), 1.5f);
                break;
            case NavPictogramKind.River:
                canvas.DrawLine(c + new Vector2(-9, 4), c + new Vector2(-2, -2), new Color(0.38f, 0.68f, 0.94f), 2.2f);
                canvas.DrawLine(c + new Vector2(-2, -2), c + new Vector2(9, 2), new Color(0.38f, 0.68f, 0.94f), 2.2f);
                break;
            case NavPictogramKind.Railway:
                canvas.DrawLine(c + new Vector2(-9, 0), c + new Vector2(9, 0), ink, 1.5f);
                for (float dx = -6; dx <= 6; dx += 4.0f)
                    canvas.DrawLine(c + new Vector2(dx, -3), c + new Vector2(dx, 3), ink, 1.2f);
                break;
            case NavPictogramKind.MajorRoad:
                canvas.DrawLine(c + new Vector2(-9, 2), c + new Vector2(9, -2), new Color(0.86f, 0.56f, 0.30f), 2.2f);
                break;
            case NavPictogramKind.Forest:
                canvas.DrawRect(new Rect2(c.X - 8, c.Y - 5, 16, 10), new Color(0.46f, 0.64f, 0.36f, 0.88f));
                break;
            case NavPictogramKind.AirfieldFriendly:
                canvas.DrawArc(c, 7.0f, 0, Mathf.Tau, 16, friendly, 1.4f);
                canvas.DrawLine(c + new Vector2(-5, 4), c + new Vector2(5, -4), ink, 2.5f);
                break;
            case NavPictogramKind.AirfieldEnemy:
                canvas.DrawArc(c, 7.0f, 0, Mathf.Tau, 16, enemy, 1.4f);
                canvas.DrawLine(c + new Vector2(-5, 4), c + new Vector2(5, -4), enemy, 2.5f);
                break;
            case NavPictogramKind.AirSpawnGate:
                canvas.DrawArc(c, 6.0f, 0, Mathf.Tau, 16, BrassCol, 1.7f);
                canvas.DrawCircle(c, 2.2f, BrassCol);
                break;
            case NavPictogramKind.AirfieldReadiness:
                canvas.DrawRect(new Rect2(c.X - 8, c.Y - 2, 16, 4.5f), outline);
                canvas.DrawRect(new Rect2(c.X - 7, c.Y - 1, 11, 2.5f), ReadinessGoodCol);
                break;
            case NavPictogramKind.ClosedPadWarning:
                DrawWarnTriangle(canvas, c, ReadinessBadCol, outline);
                break;
            case NavPictogramKind.ResupplyNeeded:
                DrawResupplyDiamond(canvas, c, SupplyConvoyCol, outline);
                break;
            case NavPictogramKind.SupplyCorridor:
                canvas.DrawLine(c + new Vector2(-9, 0), c + new Vector2(9, 0), SupplyConvoyCol, 2.0f);
                DrawSmallChevron(canvas, c, new Vector2(1, 0), SupplyConvoyCol, outline);
                break;
            case NavPictogramKind.FrontlineSector:
                canvas.DrawCircle(c, 7.0f, new Color(bomber.R, bomber.G, bomber.B, 0.22f));
                canvas.DrawArc(c, 7.0f, 0, Mathf.Tau, 16, bomber, 1.6f);
                break;
            case NavPictogramKind.StrikeTarget:
                DrawStrikeTargetIcon(canvas, c, StaticTargetKind.StrategicFacility, strike, outline);
                break;
            case NavPictogramKind.DynamicTaskZone:
                DrawDashedCircleSimple(canvas, c, 7.0f, BrassCol, 1.5f, 12);
                break;
            case NavPictogramKind.ReconConfirmed:
                canvas.DrawArc(c, 5.5f, 0, Mathf.Tau, 14, ReconCol, 1.6f);
                canvas.DrawLine(c + new Vector2(-7, 0), c + new Vector2(7, 0), ReconCol, 1.3f);
                canvas.DrawLine(c + new Vector2(0, -7), c + new Vector2(0, 7), ReconCol, 1.3f);
                break;
            case NavPictogramKind.GciRadarAlert:
                DrawDashedCircleSimple(canvas, c, 7.5f, bomber, 2.0f, 12);
                break;
            case NavPictogramKind.RadarLostZone:
                DrawDashedCircleSimple(canvas, c, 7.5f, enemy, 2.0f, 12);
                canvas.DrawLine(c + new Vector2(-4, -4), c + new Vector2(4, 4), enemy, 1.6f);
                break;
            case NavPictogramKind.ParatroopDropZone:
                DrawParachuteIcon(canvas, c, 5.5f, ParatroopDzCol, outline);
                break;
            case NavPictogramKind.FriendlyWingman:
                DrawHeadingChevron(canvas, c, 0.0, 5.8f, friendly, outline);
                break;
            case NavPictogramKind.BomberFormation:
                DrawBomberDiamond(canvas, c, 0.0, bomber, outline);
                break;
            case NavPictogramKind.EnemyFighter:
                DrawHeadingChevron(canvas, c, 180.0, 6.0f, enemy, outline);
                break;
        }
    }

    private void DrawStrikeTargetIcon(Control canvas, Vector2 p, StaticTargetKind kind, Color col, Color outline)
    {
        switch (kind)
        {
            case StaticTargetKind.Bridge:
                canvas.DrawLine(p + new Vector2(-6, -2), p + new Vector2(6, -2), outline, 3.6f);
                canvas.DrawLine(p + new Vector2(-6, 2), p + new Vector2(6, 2), outline, 3.6f);
                canvas.DrawLine(p + new Vector2(-6, -2), p + new Vector2(6, -2), col, 1.8f);
                canvas.DrawLine(p + new Vector2(-6, 2), p + new Vector2(6, 2), col, 1.8f);
                break;
            case StaticTargetKind.AaaRadar:
                canvas.DrawArc(p, 5.2f, 0, Mathf.Tau, 14, outline, 2.8f);
                canvas.DrawArc(p, 5.2f, 0, Mathf.Tau, 14, col, 1.6f);
                canvas.DrawCircle(p, 2.0f, col);
                break;
            default:
                const float r = 4.6f;
                canvas.DrawArc(p, r + 1.8f, 0, Mathf.Tau, 14, outline, 2.2f);
                canvas.DrawArc(p, r + 1.8f, 0, Mathf.Tau, 14, col, 1.3f);
                canvas.DrawLine(p + new Vector2(-r, -r), p + new Vector2(r, r), col, 1.8f);
                canvas.DrawLine(p + new Vector2(-r, r), p + new Vector2(r, -r), col, 1.8f);
                break;
        }
    }

    private void DrawSectorNameBanner(
        Control canvas, Font font, Rect2 chartRect, Vector2 p, string label, Color col, Color bg, bool largeMap)
    {
        if (string.IsNullOrWhiteSpace(label)) return;
        int fz = largeMap ? 11 : 9;
        float w = MathF.Min(164.0f, font.GetStringSize(label, HorizontalAlignment.Left, -1.0f, fz).X + 12.0f);
        float h = fz + 6.0f;
        float x = Math.Clamp(p.X - w * 0.5f, chartRect.Position.X + 4.0f, MathF.Max(chartRect.Position.X + 4.0f, chartRect.End.X - w - 4.0f));
        float bestY = Math.Clamp(p.Y - h * 0.5f, chartRect.Position.Y + 4.0f, MathF.Max(chartRect.Position.Y + 4.0f, chartRect.End.Y - h - 4.0f));

        ReadOnlySpan<float> offsets = [0.0f, -h - 6.0f, h + 6.0f, -(h + 6.0f) * 2.0f, (h + 6.0f) * 2.0f];
        for (int o = 0; o < offsets.Length; o++)
        {
            float cy = Math.Clamp(p.Y - h * 0.5f + offsets[o], chartRect.Position.Y + 4.0f, MathF.Max(chartRect.Position.Y + 4.0f, chartRect.End.Y - h - 4.0f));
            Rect2 cand = new(x, cy, w, h);
            bool hit = false;
            for (int j = 0; j < _placedLabelCount; j++)
            {
                if (cand.Intersects(_placedLabels[j])) { hit = true; break; }
            }
            if (!hit) { bestY = cy; break; }
        }

        Rect2 box = new(x, bestY, w, h);
        if (_placedLabelCount < MaxLabelBoxes) _placedLabels[_placedLabelCount++] = box;
        canvas.DrawRect(box, bg);
        canvas.DrawRect(box, new Color(col.R, col.G, col.B, 0.80f), filled: false, width: 1.2f);
        canvas.DrawString(font, new Vector2(x + 4.0f, bestY + fz + 1.5f), label, HorizontalAlignment.Center, w - 8.0f, fz, col);
    }

    private void DrawOffscreenEdgeBadge(
        Control canvas, Font font, Rect2 chartRect, in NavOffscreenPointer edge, string name, Color col, Color bg)
    {
        Vector2 ep = UvToScreen(chartRect, edge.EdgeU, edge.EdgeV);
        DrawHeadingChevron(canvas, ep, edge.BearingDeg, 6.5f, col, new Color(0.06f, 0.08f, 0.10f, 0.95f));
        string txt = string.Create(CultureInfo.InvariantCulture, $"{edge.BearingDeg:000}° {edge.DistanceKm:0}km {name}");
        float w = MathF.Min(140.0f, font.GetStringSize(txt, HorizontalAlignment.Left, -1.0f, 9).X + 8.0f);
        float bx = Math.Clamp(ep.X - w * 0.5f, chartRect.Position.X + 4.0f, chartRect.End.X - w - 4.0f);
        float by = ep.Y < chartRect.Position.Y + 26.0f ? ep.Y + 9.0f : ep.Y - 21.0f;
        canvas.DrawRect(new Rect2(bx, by, w, 14.0f), bg);
        canvas.DrawRect(new Rect2(bx, by, w, 14.0f), col, filled: false, width: 1.0f);
        canvas.DrawString(font, new Vector2(bx + 3.0f, by + 11.0f), txt, HorizontalAlignment.Center, w - 6.0f, 9, col);
    }

    private void DrawHeadingChevron(Control canvas, Vector2 p, double hdgDeg, float sz, Color col, Color outline)
    {
        double rad = hdgDeg * Math.PI / 180.0;
        Vector2 fwd = new((float)Math.Sin(rad), (float)-Math.Cos(rad));
        Vector2 right = new(-fwd.Y, fwd.X);
        float os = sz + 1.1f;
        _triScratch[0] = p + fwd * os;
        _triScratch[1] = p - fwd * (os * 0.7f) + right * (os * 0.76f);
        _triScratch[2] = p - fwd * (os * 0.7f) - right * (os * 0.76f);
        canvas.DrawColoredPolygon(_triScratch, outline);

        _triScratch[0] = p + fwd * sz;
        _triScratch[1] = p - fwd * (sz * 0.68f) + right * (sz * 0.72f);
        _triScratch[2] = p - fwd * (sz * 0.68f) - right * (sz * 0.72f);
        canvas.DrawColoredPolygon(_triScratch, col);
    }

    private void DrawBomberDiamond(Control canvas, Vector2 p, double hdgDeg, Color col, Color outline)
    {
        const float r = 5.0f;
        _polyScratch[0] = p + new Vector2(0, -r - 1); _polyScratch[1] = p + new Vector2(r + 1, 0);
        _polyScratch[2] = p + new Vector2(0, r + 1); _polyScratch[3] = p + new Vector2(-r - 1, 0);
        canvas.DrawColoredPolygon(_polyScratch, outline);
        _polyScratch[0] = p + new Vector2(0, -r); _polyScratch[1] = p + new Vector2(r, 0);
        _polyScratch[2] = p + new Vector2(0, r); _polyScratch[3] = p + new Vector2(-r, 0);
        canvas.DrawColoredPolygon(_polyScratch, col);
        double rad = hdgDeg * Math.PI / 180.0;
        Vector2 dir = new((float)Math.Sin(rad), (float)-Math.Cos(rad));
        canvas.DrawLine(p + dir * r, p + dir * (r + 4.5f), col, 1.5f);
    }

    private void DrawSmallChevron(Control canvas, Vector2 p, Vector2 dirRaw, Color col, Color outline)
    {
        float len = dirRaw.Length();
        Vector2 fwd = len > 0.5f ? dirRaw / len : new Vector2(1, 0);
        Vector2 right = new(-fwd.Y, fwd.X);
        const float sz = 4.6f;
        _triScratch[0] = p + fwd * (sz + 1);
        _triScratch[1] = p - fwd * (sz * 0.65f) + right * (sz * 0.8f);
        _triScratch[2] = p - fwd * (sz * 0.65f) - right * (sz * 0.8f);
        canvas.DrawColoredPolygon(_triScratch, outline);
        _triScratch[0] = p + fwd * sz;
        _triScratch[1] = p - fwd * (sz * 0.55f) + right * (sz * 0.65f);
        _triScratch[2] = p - fwd * (sz * 0.55f) - right * (sz * 0.65f);
        canvas.DrawColoredPolygon(_triScratch, col);
    }

    private void DrawWarnTriangle(Control canvas, Vector2 wc, Color col, Color outline)
    {
        _triScratch[0] = wc + new Vector2(0, -5); _triScratch[1] = wc + new Vector2(5, 4); _triScratch[2] = wc + new Vector2(-5, 4);
        canvas.DrawColoredPolygon(_triScratch, outline);
        _triScratch[0] = wc + new Vector2(0, -3.5f); _triScratch[1] = wc + new Vector2(3.6f, 3); _triScratch[2] = wc + new Vector2(-3.6f, 3);
        canvas.DrawColoredPolygon(_triScratch, col);
        canvas.DrawLine(wc + new Vector2(0, -1.8f), wc + new Vector2(0, 0.9f), Colors.White, 1.2f);
    }

    private void DrawResupplyDiamond(Control canvas, Vector2 sc, Color col, Color outline)
    {
        const float r = 4.2f;
        _polyScratch[0] = sc + new Vector2(0, -r); _polyScratch[1] = sc + new Vector2(r, 0);
        _polyScratch[2] = sc + new Vector2(0, r); _polyScratch[3] = sc + new Vector2(-r, 0);
        canvas.DrawColoredPolygon(_polyScratch, outline);
        for (int k = 0; k < 4; k++) canvas.DrawLine(_polyScratch[k], _polyScratch[(k + 1) & 3], col, 1.3f);
        canvas.DrawLine(sc + new Vector2(-2, 0), sc + new Vector2(2, 0), col, 1.1f);
        canvas.DrawLine(sc + new Vector2(0, -2), sc + new Vector2(0, 2), col, 1.1f);
    }

    private static void DrawParachuteIcon(Control canvas, Vector2 c, float r, Color col, Color outline)
    {
        canvas.DrawArc(c, r, Mathf.Pi, Mathf.Tau, 10, outline, 2.5f);
        canvas.DrawArc(c, r, Mathf.Pi, Mathf.Tau, 10, col, 1.5f);
        Vector2 foot = c + new Vector2(0, r * 1.15f);
        canvas.DrawLine(c + new Vector2(-r * 0.8f, 0), foot, col, 1.0f);
        canvas.DrawLine(c, foot, col, 1.0f);
        canvas.DrawLine(c + new Vector2(r * 0.8f, 0), foot, col, 1.0f);
        canvas.DrawCircle(foot, 1.5f, col);
    }

    private static void DrawClippedFilledDiscOutline(Control canvas, Rect2 clip, Vector2 c, float r, Color col, Color? contestedCol)
    {
        DrawClippedCircle(canvas, clip, c, r, new Color(col.R, col.G, col.B, 0.56f), 1.5f, 44);
        if (contestedCol is { } cc)
            DrawDashedClippedCircle(canvas, clip, c, r + 3.0f, new Color(cc.R, cc.G, cc.B, 0.84f), 1.6f, 24);
    }

    private static void DrawDashedClippedCircle(Control canvas, Rect2 clip, Vector2 c, float r, Color col, float w, int segs)
    {
        float step = Mathf.Tau / segs;
        for (int i = 0; i < segs; i += 2)
        {
            Vector2 a = c + new Vector2(MathF.Cos(i * step) * r, MathF.Sin(i * step) * r);
            Vector2 b = c + new Vector2(MathF.Cos((i + 1) * step) * r, MathF.Sin((i + 1) * step) * r);
            if (TryClipSegment(a, b, clip, out Vector2 ca, out Vector2 cb))
                canvas.DrawLine(ca, cb, col, w, antialiased: true);
        }
    }

    private static void DrawDashedCircleSimple(Control canvas, Vector2 c, float r, Color col, float w, int segs)
    {
        float step = Mathf.Tau / segs;
        for (int i = 0; i < segs; i += 2)
            canvas.DrawArc(c, r, i * step, (i + 1) * step, 4, col, w, antialiased: true);
    }

    internal static void DrawDashedLine(Control canvas, Vector2 a, Vector2 b, Color col, float w, float dash, float gap)
    {
        Vector2 d = b - a;
        float len = d.Length();
        if (len < 1.0f) return;
        Vector2 dir = d / len;
        for (float s = 0.0f; s < len; s += dash + gap)
            canvas.DrawLine(a + dir * s, a + dir * MathF.Min(s + dash, len), col, w, antialiased: true);
    }

    internal static string ShortenSectorName(string name, bool largeMap)
    {
        if (string.IsNullOrWhiteSpace(name)) return string.Empty;
        string s = name.Trim();
        int cap = largeMap ? 26 : 16;
        if (s.Length <= cap) return s;
        int amp = s.IndexOf('&');
        if (!largeMap && amp > 2 && amp <= cap) return s.Substring(0, amp).TrimEnd();
        return s.Substring(0, cap - 1).TrimEnd() + ".";
    }

    internal static string FormatEte(double seconds)
    {
        if (!double.IsFinite(seconds) || seconds < 1.0 || seconds > 36000.0) return string.Empty;
        int total = (int)Math.Round(seconds);
        int mins = total / 60;
        int secs = total % 60;
        return string.Create(CultureInfo.InvariantCulture, $"{mins}m{secs:00}s");
    }
}
