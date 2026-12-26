using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;

namespace IronSkies.Game;

/// <summary>
/// Online Theatre Operations Phase 3 logistics overlay for the in-flight pilot kneeboard
/// (ADR-0063 / Spec 0129): draws rear-to-front supply corridors, friendly airfield readiness bars,
/// damaged-pad warnings, supply-needed badges, softened paratroop drop zones, and active chute
/// drops with strictly zero enemy GPS pins and zero per-frame heap allocations.
/// </summary>
public sealed partial class KneeboardMapPanel : Control
{
    private static readonly Color SupplyIntactDay = new(0.46f, 0.52f, 0.24f, 0.72f);
    private static readonly Color SupplyConvoyCol = new(0.95f, 0.78f, 0.26f, 0.92f);
    private static readonly Color SupplyDepotDmgCol = new(0.92f, 0.52f, 0.16f, 0.88f);
    private static readonly Color SupplyCutCol = new(0.90f, 0.22f, 0.20f, 0.94f);
    private static readonly Color ReadinessGoodCol = new(0.32f, 0.78f, 0.44f, 0.95f);
    private static readonly Color ReadinessWarnCol = new(0.94f, 0.70f, 0.20f, 0.95f);
    private static readonly Color ReadinessBadCol = new(0.90f, 0.26f, 0.24f, 0.95f);
    private static readonly Color ParatroopDzCol = new(0.24f, 0.84f, 0.68f, 0.92f);
    private static readonly Color SupplyNeededCol = new(0.96f, 0.80f, 0.34f, 0.95f);

    private static readonly Vector2[] ConvoyChevronPts = new Vector2[3];
    private static readonly Vector2[] PadWarnTriPts = new Vector2[3];
    private static readonly Vector2[] SupplyDiamondPts = new Vector2[4];
    private static readonly string[] RepairMinuteStrings = BuildRepairMinuteStrings();

    private OnlineLogisticsStatePacket? _onlineLogistics;
    private readonly Dictionary<string, OnlineBriefingAirfield> _onlineBriefingAfById = new(StringComparer.OrdinalIgnoreCase);
    private readonly string[] _chuteLabelCache = new string[65];
    private string _lblSupplyBadge = "SUPPLY";
    private string _lblDropDzBadge = "DROP DZ";

    /// <summary>
    /// Supplies live Phase 3 logistics state (<c>TypeLogisticsState = 53</c>) and operation
    /// airfield coordinates to render on the in-flight pilot kneeboard chart.
    /// </summary>
    public void SetOnlineLogisticsOverlay(
        OnlineLogisticsStatePacket? logistics,
        IReadOnlyList<OnlineBriefingAirfield>? briefingAirfields = null)
    {
        _onlineLogistics = logistics;
        if (briefingAirfields is not null)
        {
            _onlineBriefingAfById.Clear();
            for (int i = 0; i < briefingAirfields.Count; i++)
                if (!string.IsNullOrWhiteSpace(briefingAirfields[i].AirfieldId))
                    _onlineBriefingAfById[briefingAirfields[i].AirfieldId] = briefingAirfields[i];
        }

        if (_hasSnapshot) QueueRedraw();
    }

    private void RefreshOnlineLogisticsLabels()
    {
        _lblSupplyBadge = LocalizationService.Tr("online.logistics.map_badge_resupply");
        _lblDropDzBadge = LocalizationService.Tr("online.transport.map_badge_drop");
        for (int i = 0; i < _chuteLabelCache.Length; i++)
            _chuteLabelCache[i] = LocalizationService.Tr("online.transport.map_badge_chutes", i);
    }

    private void DrawOnlineLogisticsOverlay(in KneeboardPalette pal, bool beforeAirfields)
    {
        if (_onlineLogistics is null) return;
        KneeboardPlayerSnapshot player = _model.Player;
        if (!player.UseGlobeGeodetic) return;

        double halfExtentM = _model.ActiveZoom.HalfExtentMeters;
        double cosLat = Math.Clamp(Math.Cos(player.LatDeg * DeterministicMath.DegToRad), 0.25, 1.0);
        Color backdrop = ToColor(pal.ChartBackground);
        backdrop.A = 0.82f;
        Color outline = ToColor(pal.PlayerOutline);

        if (beforeAirfields) { DrawOnlineSupplyCorridors(in player, halfExtentM, cosLat, backdrop, outline); return; }
        DrawOnlineAirfieldLogisticsMarkers(in player, halfExtentM, cosLat, backdrop, outline);
        DrawOnlineParatroopMarkers(in player, halfExtentM, cosLat, backdrop, outline);
    }

    private void DrawOnlineSupplyCorridors(
        in KneeboardPlayerSnapshot player,
        double halfExtentM,
        double cosLat,
        Color backdrop,
        Color outline)
    {
        IReadOnlyList<OnlineLogisticsLinkState> links = _onlineLogistics!.Links;
        if (links.Count == 0)
        {
            return;
        }

        float clipMinX = ChartMarginX + 2.0f;
        float clipMaxX = ChartMarginX + ChartSize - 2.0f;
        float clipMinY = ChartTop + 2.0f;
        float clipMaxY = ChartTop + ChartSize - 2.0f;
        double nowMs = Time.GetTicksMsec();

        for (int i = 0; i < links.Count; i++)
        {
            OnlineLogisticsLinkState l = links[i];
            ProjectOnlineGeoUnclamped(l.FromLat, l.FromLon, in player, halfExtentM, cosLat, out Vector2 rawA);
            ProjectOnlineGeoUnclamped(l.ToLat, l.ToLon, in player, halfExtentM, cosLat, out Vector2 rawB);
            if (!TryClipSegmentToRect(rawA, rawB, clipMinX, clipMinY, clipMaxX, clipMaxY, out Vector2 a, out Vector2 b))
            {
                continue;
            }

            bool isEnemy = _onlinePlayerCoalition.Length > 0
                && !string.IsNullOrWhiteSpace(l.Coalition)
                && !string.Equals(l.Coalition, _onlinePlayerCoalition, StringComparison.OrdinalIgnoreCase);
            float alphaScale = isEnemy ? 0.62f : 1.0f;

            switch (l.Status)
            {
                case LogisticsLinkStatus.ConvoyEnRoute:
                {
                    Color col = new(SupplyConvoyCol.R, SupplyConvoyCol.G, SupplyConvoyCol.B, SupplyConvoyCol.A * alphaScale);
                    DrawLine(a, b, col, 1.9f, antialiased: true);
                    float phase = (float)((nowMs * 0.00024 + i * 0.27) % 1.0);
                    Vector2 mp = a.Lerp(b, phase);
                    DrawConvoyChevron(mp, b - a, col, outline);
                    break;
                }

                case LogisticsLinkStatus.DepotDamaged:
                {
                    Color col = new(SupplyDepotDmgCol.R, SupplyDepotDmgCol.G, SupplyDepotDmgCol.B, SupplyDepotDmgCol.A * alphaScale);
                    DrawKneeboardDashedLine(a, b, col, 1.7f, 6.0f, 4.0f);
                    break;
                }

                case LogisticsLinkStatus.BridgeCut:
                case LogisticsLinkStatus.RailCut:
                {
                    Color col = new(SupplyCutCol.R, SupplyCutCol.G, SupplyCutCol.B, SupplyCutCol.A * alphaScale);
                    DrawKneeboardDashedLine(a, b, col, 1.8f, 4.0f, 5.0f);
                    Vector2 mid = (a + b) * 0.5f;
                    DrawLine(mid + new Vector2(-4.0f, -4.0f), mid + new Vector2(4.0f, 4.0f), outline, 2.8f, antialiased: true);
                    DrawLine(mid + new Vector2(-4.0f, 4.0f), mid + new Vector2(4.0f, -4.0f), outline, 2.8f, antialiased: true);
                    DrawLine(mid + new Vector2(-4.0f, -4.0f), mid + new Vector2(4.0f, 4.0f), col, 1.6f, antialiased: true);
                    DrawLine(mid + new Vector2(-4.0f, 4.0f), mid + new Vector2(4.0f, -4.0f), col, 1.6f, antialiased: true);
                    if (l.RepairRemainingS > 1.0)
                    {
                        int mins = Math.Clamp((int)Math.Ceiling(l.RepairRemainingS / 60.0), 1, RepairMinuteStrings.Length - 1);
                        DrawAnchoredLabel(mid, RepairMinuteStrings[mins], 1, -1, 5.0f, 8, col, backdrop);
                    }

                    break;
                }

                default:
                {
                    Color col = new(SupplyIntactDay.R, SupplyIntactDay.G, SupplyIntactDay.B, SupplyIntactDay.A * alphaScale);
                    if (l.CorridorKind == LogisticsCorridorKind.Sea)
                    {
                        DrawKneeboardDashedLine(a, b, col, 1.4f, 4.0f, 4.0f);
                    }
                    else
                    {
                        DrawLine(a, b, col, 1.5f, antialiased: true);
                    }

                    break;
                }
            }
        }
    }

    private void DrawOnlineAirfieldLogisticsMarkers(
        in KneeboardPlayerSnapshot player,
        double halfExtentM,
        double cosLat,
        Color backdrop,
        Color outline)
    {
        IReadOnlyList<OnlineLogisticsAirfield> airfields = _onlineLogistics!.Airfields;
        if (airfields.Count == 0 || _onlineBriefingAfById.Count == 0)
        {
            return;
        }

        for (int i = 0; i < airfields.Count; i++)
        {
            OnlineLogisticsAirfield laf = airfields[i];
            if (!_onlineBriefingAfById.TryGetValue(laf.AirfieldId, out OnlineBriefingAirfield afBrief))
            {
                continue;
            }

            // Show live readiness/pad internals only for friendly airfields (zero enemy intel leak).
            if (_onlinePlayerCoalition.Length > 0
                && !string.Equals(afBrief.Coalition, _onlinePlayerCoalition, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            if (!TryProjectOnlineGeo(afBrief.Lat, afBrief.Lon, in player, halfExtentM, cosLat, out Vector2 p, marginPx: -12.0f))
            {
                continue;
            }

            // Compact readiness bar (0..100%) beneath friendly airfield marker.
            const float barW = 20.0f;
            const float barH = 3.2f;
            float barX = p.X - barW * 0.5f;
            float barY = p.Y + 9.5f;
            Color fillCol = laf.ReadinessPercent >= 70
                ? ReadinessGoodCol
                : (laf.ReadinessPercent >= 30 ? ReadinessWarnCol : ReadinessBadCol);
            DrawRect(new Rect2(barX - 0.8f, barY - 0.8f, barW + 1.6f, barH + 1.6f), outline);
            DrawRect(new Rect2(barX, barY, barW * (laf.ReadinessPercent / 100.0f), barH), fillCol);

            // Damaged/closed pad warning triangle icon.
            if (laf.ClosedPadCount > 0)
            {
                Vector2 wc = p + new Vector2(11.5f, -7.0f);
                PadWarnTriPts[0] = wc + new Vector2(0.0f, -5.0f);
                PadWarnTriPts[1] = wc + new Vector2(5.0f, 4.0f);
                PadWarnTriPts[2] = wc + new Vector2(-5.0f, 4.0f);
                DrawColoredPolygon(PadWarnTriPts, outline);
                PadWarnTriPts[0] = wc + new Vector2(0.0f, -3.6f);
                PadWarnTriPts[1] = wc + new Vector2(3.6f, 3.0f);
                PadWarnTriPts[2] = wc + new Vector2(-3.6f, 3.0f);
                DrawColoredPolygon(PadWarnTriPts, ReadinessBadCol);
                DrawLine(wc + new Vector2(0.0f, -1.8f), wc + new Vector2(0.0f, 0.9f), Colors.White, 1.2f, antialiased: true);
                DrawCircle(wc + new Vector2(0.0f, 2.0f), 0.7f, Colors.White);
            }

            // Subtle supply-needed marker guiding C-47 / Ju 52/3m transport pilots.
            if (laf.NeedsResupply)
            {
                Vector2 sc = p + new Vector2(-11.5f, -7.0f);
                const float r = 4.0f;
                SupplyDiamondPts[0] = sc + new Vector2(0.0f, -r);
                SupplyDiamondPts[1] = sc + new Vector2(r, 0.0f);
                SupplyDiamondPts[2] = sc + new Vector2(0.0f, r);
                SupplyDiamondPts[3] = sc + new Vector2(-r, 0.0f);
                DrawColoredPolygon(SupplyDiamondPts, outline);
                DrawLine(SupplyDiamondPts[0], SupplyDiamondPts[1], SupplyNeededCol, 1.3f, antialiased: true);
                DrawLine(SupplyDiamondPts[1], SupplyDiamondPts[2], SupplyNeededCol, 1.3f, antialiased: true);
                DrawLine(SupplyDiamondPts[2], SupplyDiamondPts[3], SupplyNeededCol, 1.3f, antialiased: true);
                DrawLine(SupplyDiamondPts[3], SupplyDiamondPts[0], SupplyNeededCol, 1.3f, antialiased: true);
                DrawLine(sc + new Vector2(-2.0f, 0.0f), sc + new Vector2(2.0f, 0.0f), SupplyNeededCol, 1.1f);
                DrawLine(sc + new Vector2(0.0f, -2.0f), sc + new Vector2(0.0f, 2.0f), SupplyNeededCol, 1.1f);
                if (laf.ReadinessPercent < 85 || laf.ClosedPadCount > 0)
                {
                    DrawAnchoredLabel(p, _lblSupplyBadge, -1, 1, 12.0f, 8, SupplyNeededCol, backdrop);
                }
            }
        }
    }

    private void DrawOnlineParatroopMarkers(
        in KneeboardPlayerSnapshot player, double halfExtentM, double cosLat, Color backdrop, Color outline)
    {
        IReadOnlyList<OnlineLogisticsSectorState> sectors = _onlineLogistics!.Sectors;
        if (sectors.Count == 0 || _onlineSectors is null || _onlineSectors.Count == 0) return;
        float pulse = 0.76f + 0.24f * MathF.Sin((float)(Time.GetTicksMsec() * 0.006));
        for (int i = 0; i < sectors.Count; i++)
        {
            OnlineLogisticsSectorState ls = sectors[i];
            if ((!ls.ParatroopDroppable && ls.ActiveChuteCount == 0)
                || !TryFindOnlineSectorGeo(ls.SectorId, out OnlineFrontlineSector geo)
                || !TryProjectOnlineGeo(geo.Lat, geo.Lon, in player, halfExtentM, cosLat, out Vector2 p, marginPx: 32.0f)) continue;

            if (ls.ParatroopDroppable && !(_onlinePlayerCoalition.Length > 0 && !geo.Contested
                && string.Equals(geo.OwnerCoalition, _onlinePlayerCoalition, StringComparison.OrdinalIgnoreCase)))
            {
                float r = Math.Clamp((float)(geo.RadiusKm * 1000.0 / (halfExtentM * 2.0) * ChartSize) * 0.65f, 8.0f, ChartSize * 0.34f);
                DrawDashedKneeboardCircle(p, r, ParatroopDzCol, 1.5f, 16);
                DrawKneeboardParachuteIcon(p + new Vector2(0.0f, -2.0f), 5.0f, ParatroopDzCol, outline);
                DrawAnchoredLabel(p, _lblDropDzBadge, 1, 1, 8.0f, 8, ParatroopDzCol, backdrop);
            }

            if (ls.ActiveChuteCount > 0)
            {
                Color chuteCol = new(0.42f, 0.98f, 0.80f, pulse);
                Vector2 cp = p + new Vector2(0.0f, -10.0f);
                DrawKneeboardParachuteIcon(cp, 6.2f, chuteCol, outline);
                string lbl = _chuteLabelCache[Math.Clamp((int)ls.ActiveChuteCount, 0, _chuteLabelCache.Length - 1)];
                if (!string.IsNullOrEmpty(lbl)) DrawAnchoredLabel(cp, lbl, -1, -1, 7.0f, 8, chuteCol, backdrop);
            }
        }
    }

    private bool TryFindOnlineSectorGeo(string sectorId, out OnlineFrontlineSector sector)
    {
        if (_onlineSectors is not null)
            for (int i = 0; i < _onlineSectors.Count; i++)
                if (string.Equals(_onlineSectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase))
                { sector = _onlineSectors[i]; return true; }
        sector = default;
        return false;
    }

    private void DrawConvoyChevron(Vector2 p, Vector2 dirRaw, Color col, Color outline)
    {
        float len = dirRaw.Length();
        Vector2 fwd = len > 0.5f ? dirRaw / len : new Vector2(1.0f, 0.0f);
        Vector2 right = new(-fwd.Y, fwd.X);
        const float sz = 4.6f;

        ConvoyChevronPts[0] = p + fwd * (sz + 1.0f);
        ConvoyChevronPts[1] = p - fwd * (sz * 0.7f) + right * (sz * 0.85f);
        ConvoyChevronPts[2] = p - fwd * (sz * 0.7f) - right * (sz * 0.85f);
        DrawColoredPolygon(ConvoyChevronPts, outline);

        ConvoyChevronPts[0] = p + fwd * sz;
        ConvoyChevronPts[1] = p - fwd * (sz * 0.55f) + right * (sz * 0.65f);
        ConvoyChevronPts[2] = p - fwd * (sz * 0.55f) - right * (sz * 0.65f);
        DrawColoredPolygon(ConvoyChevronPts, col);
    }

    private void DrawKneeboardParachuteIcon(Vector2 c, float r, Color col, Color outline)
    {
        DrawArc(c, r, Mathf.Pi, Mathf.Tau, 10, outline, 2.6f, antialiased: true);
        DrawArc(c, r, Mathf.Pi, Mathf.Tau, 10, col, 1.5f, antialiased: true);
        Vector2 harness = c + new Vector2(0.0f, r * 1.15f);
        DrawLine(c + new Vector2(-r * 0.85f, 0.0f), harness, col, 1.0f, antialiased: true);
        DrawLine(c, harness, col, 1.0f, antialiased: true);
        DrawLine(c + new Vector2(r * 0.85f, 0.0f), harness, col, 1.0f, antialiased: true);
        DrawCircle(harness, 1.5f, col);
    }

    private void DrawKneeboardDashedLine(Vector2 a, Vector2 b, Color col, float w, float dash, float gap)
    {
        Vector2 d = b - a;
        float len = d.Length();
        if (len < 1.0f) return;
        Vector2 dir = d / len;
        for (float s = 0.0f; s < len; s += dash + gap)
        {
            DrawLine(a + dir * s, a + dir * MathF.Min(s + dash, len), col, w, antialiased: true);
        }
    }

    private static void ProjectOnlineGeoUnclamped(
        double latDeg,
        double lonDeg,
        in KneeboardPlayerSnapshot player,
        double halfExtentM,
        double cosLat,
        out Vector2 screenPos)
    {
        const double metersPerDegLat = 111_132.92;
        double dNorthM = (latDeg - player.LatDeg) * metersPerDegLat;
        double dEastM = (lonDeg - player.LonDeg) * metersPerDegLat * cosLat;
        double u = 0.5 + dEastM / (2.0 * halfExtentM);
        double v = 0.5 - dNorthM / (2.0 * halfExtentM);
        screenPos = new Vector2(ChartMarginX + (float)u * ChartSize, ChartTop + (float)v * ChartSize);
    }

    private static bool TryClipSegmentToRect(
        Vector2 a, Vector2 b,
        float minX, float minY, float maxX, float maxY,
        out Vector2 ca, out Vector2 cb)
    {
        float dx = b.X - a.X;
        float dy = b.Y - a.Y;
        float t0 = 0.0f;
        float t1 = 1.0f;
        if (!ClipTest(-dx, a.X - minX, ref t0, ref t1)
            || !ClipTest(dx, maxX - a.X, ref t0, ref t1)
            || !ClipTest(-dy, a.Y - minY, ref t0, ref t1)
            || !ClipTest(dy, maxY - a.Y, ref t0, ref t1))
        {
            ca = default;
            cb = default;
            return false;
        }

        ca = new Vector2(a.X + t0 * dx, a.Y + t0 * dy);
        cb = new Vector2(a.X + t1 * dx, a.Y + t1 * dy);
        return true;
    }

    private static bool ClipTest(float p, float q, ref float t0, ref float t1)
    {
        if (MathF.Abs(p) < 1e-6f) return q >= 0.0f;
        float r = q / p;
        if (p < 0.0f)
        {
            if (r > t1) return false;
            if (r > t0) t0 = r;
        }
        else
        {
            if (r < t0) return false;
            if (r < t1) t1 = r;
        }

        return true;
    }

    private static string[] BuildRepairMinuteStrings()
    {
        var arr = new string[100];
        for (int i = 0; i < arr.Length; i++)
        {
            arr[i] = string.Create(CultureInfo.InvariantCulture, $"{i}m");
        }

        return arr;
    }
}
