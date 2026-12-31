using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.Map;

/// <summary>Clickable focus target rendered inside the Large Map's <c>Radio &amp; Ops</c> drawer.</summary>
internal readonly record struct NavDrawerFocusRow(
    Rect2 Rect,
    double FocusLatDeg,
    double FocusLonDeg,
    bool HasGeo,
    double SuggestedHalfExtentM);

/// <summary>
/// Renders the scrollable Pictogram Legend (for both the Compact popover and the Large Map
/// drawer), the clickable <c>Radio &amp; Ops</c> drawer tab, and the floating Hover Pictogram
/// Inspector Tooltip (ADR-0071 / Specs 0171 &amp; 0172).
/// </summary>
internal sealed class NavigationChartLegendDrawer
{
    private const int MaxFocusRows = 64;
    private readonly NavDrawerFocusRow[] _focusRows = new NavDrawerFocusRow[MaxFocusRows];
    private int _focusRowCount;

    public float LegendContentHeight { get; private set; }
    public float RadioOpsContentHeight { get; private set; }

    public bool TryPickFocusRow(Vector2 point, out NavDrawerFocusRow row)
    {
        for (int i = 0; i < _focusRowCount; i++)
        {
            if (_focusRows[i].Rect.HasPoint(point))
            {
                row = _focusRows[i];
                return true;
            }
        }
        row = default;
        return false;
    }

    public void DrawLegendBody(
        Control canvas,
        Font font,
        Rect2 bodyRect,
        float scrollY,
        bool includeOnlineItems,
        NavigationChartRenderer renderer,
        in KneeboardPalette pal)
    {
        _focusRowCount = 0;
        Color ink = NavigationChartRenderer.ToColor(pal.HeaderText);
        Color muted = NavigationChartRenderer.ToColor(pal.HeaderSubtext);
        Color rule = NavigationChartRenderer.ToColor(pal.InnerRule);
        Color accent = NavigationChartRenderer.ToColor(pal.HeaderAccent);
        Color swatchBg = NavigationChartRenderer.ToColor(pal.HeaderBackground);
        swatchBg.A = 0.95f;

        IReadOnlyList<NavLegendItem> items = NavigationChartLegendCatalog.Items;
        float padX = 10.0f;
        float contentW = MathF.Max(140.0f, bodyRect.Size.X - padX * 2.0f);
        float textW = MathF.Max(90.0f, contentW - 36.0f);
        float y = bodyRect.Position.Y + 6.0f - scrollY;
        float startY = y;

        NavLegendCategory? currentCat = null;

        for (int i = 0; i < items.Count; i++)
        {
            NavLegendItem item = items[i];
            if (item.OnlineOnly && !includeOnlineItems) continue;

            if (currentCat != item.Category)
            {
                currentCat = item.Category;
                if (y > startY + 2.0f) y += 6.0f;

                float catH = 20.0f;
                if (y >= bodyRect.Position.Y && y + catH <= bodyRect.End.Y)
                {
                    string catTitle = TrOrFallback(NavigationChartLegendCatalog.CategoryLocaleKey(item.Category), item.Category.ToString());
                    canvas.DrawLine(new Vector2(bodyRect.Position.X + padX, y + catH - 2.0f),
                        new Vector2(bodyRect.End.X - padX, y + catH - 2.0f), rule, 1.0f);
                    canvas.DrawString(font, new Vector2(bodyRect.Position.X + padX, y + 14.0f),
                        catTitle.ToUpperInvariant(), HorizontalAlignment.Left, contentW, 10, accent);
                }
                y += catH + 4.0f;
            }

            string title = TrOrFallback(item.TitleKey, item.Kind.ToString());
            string desc = TrOrFallback(item.DescriptionKey, string.Empty);

            int descLines = EstimateWrappedLines(font, desc, 10, textW);
            float rowH = MathF.Max(34.0f, 16.0f + descLines * 13.0f + 6.0f);

            if (y >= bodyRect.Position.Y && y + rowH <= bodyRect.End.Y)
            {
                Rect2 swRect = new(bodyRect.Position.X + padX, y + 3.0f, 28.0f, 24.0f);
                canvas.DrawRect(swRect, swatchBg);
                canvas.DrawRect(swRect, rule, filled: false, width: 1.0f);
                renderer.DrawPictogramSwatch(canvas, swRect.GetCenter(), item.Kind, in pal);

                float tx = bodyRect.Position.X + padX + 36.0f;
                canvas.DrawString(font, new Vector2(tx, y + 13.0f), title, HorizontalAlignment.Left, textW, 11, ink);
                if (desc.Length > 0)
                {
                    DrawWrappedText(canvas, font, desc, new Vector2(tx, y + 26.0f), textW, 10, 13.0f, muted, maxLines: 4);
                }
            }

            y += rowH + 3.0f;
        }

        LegendContentHeight = MathF.Max(0.0f, (y - startY) + 12.0f);
    }

    public void DrawRadioAndOpsBody(
        Control canvas,
        Font font,
        Rect2 bodyRect,
        float scrollY,
        IReadOnlyList<NavRadioLogEntry> radioLog,
        IReadOnlyList<OnlineFrontlineSector>? sectors,
        IReadOnlyList<OnlineStaticTargetStatus>? targets,
        IReadOnlyList<OnlineDynamicTaskSlot>? tasks,
        string playerCoalition,
        NavigationChartViewportModel vp,
        in KneeboardPalette pal)
    {
        _focusRowCount = 0;
        Color ink = NavigationChartRenderer.ToColor(pal.HeaderText);
        Color muted = NavigationChartRenderer.ToColor(pal.HeaderSubtext);
        Color rule = NavigationChartRenderer.ToColor(pal.InnerRule);
        Color accent = NavigationChartRenderer.ToColor(pal.HeaderAccent);
        Color friendlyCol = new(0.42f, 0.76f, 0.98f, 0.98f);
        Color enemyCol = new(0.96f, 0.42f, 0.36f, 0.98f);
        Color bomberCol = new(0.98f, 0.74f, 0.28f, 0.98f);
        if (pal.NightFactor > 0.45f)
        {
            friendlyCol = NavigationChartRenderer.ToColor(pal.HeaderText);
            enemyCol = NavigationChartRenderer.ToColor(pal.EnemyColor);
            bomberCol = NavigationChartRenderer.ToColor(pal.HeaderAccent);
        }
        Color cardBg = NavigationChartRenderer.ToColor(pal.HeaderBackground);
        cardBg.A = 0.92f;

        float padX = 10.0f;
        float contentW = MathF.Max(150.0f, bodyRect.Size.X - padX * 2.0f);
        float y = bodyRect.Position.Y + 6.0f - scrollY;
        float startY = y;

        // 1. Recent Radio Transmissions (newest first).
        string radioHdr = TrOrFallback("navmap.radio_header", "RECENT RADIO & GCI");
        if (y >= bodyRect.Position.Y && y + 20.0f <= bodyRect.End.Y)
        {
            canvas.DrawLine(new Vector2(bodyRect.Position.X + padX, y + 18.0f), new Vector2(bodyRect.End.X - padX, y + 18.0f), rule, 1.0f);
            canvas.DrawString(font, new Vector2(bodyRect.Position.X + padX, y + 13.0f), radioHdr.ToUpperInvariant(), HorizontalAlignment.Left, contentW, 10, accent);
        }
        y += 24.0f;

        if (radioLog.Count == 0)
        {
            string emptyMsg = TrOrFallback("navmap.radio_empty", "No tactical radio calls received yet.");
            if (y >= bodyRect.Position.Y && y + 24.0f <= bodyRect.End.Y)
            {
                DrawWrappedText(canvas, font, emptyMsg, new Vector2(bodyRect.Position.X + padX, y + 12.0f), contentW, 10, 13.0f, muted, 2);
            }
            y += 30.0f;
        }
        else
        {
            for (int i = radioLog.Count - 1; i >= 0; i--)
            {
                NavRadioLogEntry entry = radioLog[i];
                int lines = EstimateWrappedLines(font, entry.Text, 10, contentW - 14.0f);
                float cardH = 18.0f + MathF.Min(4, lines) * 13.0f + 8.0f;
                Rect2 cardRect = new(bodyRect.Position.X + padX, y, contentW, cardH);

                if (y >= bodyRect.Position.Y && y + cardH <= bodyRect.End.Y)
                {
                    Color stripCol = entry.CalloutKind switch
                    {
                        OnlineGciCalloutKind.BomberRaid or OnlineGciCalloutKind.RadarLost => enemyCol,
                        OnlineGciCalloutKind.StrikeVector or OnlineGciCalloutKind.SupplyVector or OnlineGciCalloutKind.TaskAssigned => friendlyCol,
                        _ => bomberCol,
                    };

                    canvas.DrawRect(cardRect, cardBg);
                    canvas.DrawRect(new Rect2(cardRect.Position.X, cardRect.Position.Y, 3.0f, cardRect.Size.Y), stripCol);
                    canvas.DrawRect(cardRect, rule, filled: false, width: 1.0f);

                    string hdr = string.IsNullOrWhiteSpace(entry.SectorName)
                        ? entry.Tag
                        : $"{entry.Tag} · {entry.SectorName}";
                    canvas.DrawString(font, new Vector2(cardRect.Position.X + 8.0f, y + 13.0f), hdr, HorizontalAlignment.Left, contentW - 14.0f, 10, stripCol);
                    DrawWrappedText(canvas, font, entry.Text, new Vector2(cardRect.Position.X + 8.0f, y + 27.0f), contentW - 14.0f, 10, 13.0f, ink, 4);

                    if (entry.HasFocusGeo && _focusRowCount < MaxFocusRows)
                    {
                        Rect2 clipped = cardRect.Intersection(bodyRect);
                        if (clipped.Size.Y > 4.0f)
                        {
                            _focusRows[_focusRowCount++] = new NavDrawerFocusRow(clipped, entry.FocusLatDeg, entry.FocusLonDeg, true, 65_000.0);
                        }
                    }
                }
                y += cardH + 5.0f;
            }
        }

        // 2. Active Online Sectors & Strike Objectives with live pilot-relative vector.
        bool hasOps = (sectors is { Count: > 0 }) || (targets is { Count: > 0 }) || (tasks is { Count: > 0 });
        if (hasOps)
        {
            y += 6.0f;
            string opsHdr = TrOrFallback("navmap.ops_header", "SECTORS & OBJECTIVES (CLICK TO FOCUS)");
            if (y >= bodyRect.Position.Y && y + 20.0f <= bodyRect.End.Y)
            {
                canvas.DrawLine(new Vector2(bodyRect.Position.X + padX, y + 18.0f), new Vector2(bodyRect.End.X - padX, y + 18.0f), rule, 1.0f);
                canvas.DrawString(font, new Vector2(bodyRect.Position.X + padX, y + 13.0f), opsHdr.ToUpperInvariant(), HorizontalAlignment.Left, contentW, 10, accent);
            }
            y += 24.0f;

            if (sectors is { Count: > 0 })
            {
                for (int i = 0; i < sectors.Count; i++)
                {
                    OnlineFrontlineSector s = sectors[i];
                    vp.ComputeLegFromPlayer(0, 0, s.Lat, s.Lon, out double brg, out int clk, out double distKm, out _);
                    bool isFriendly = playerCoalition.Length > 0
                        && string.Equals(s.OwnerCoalition, playerCoalition, StringComparison.OrdinalIgnoreCase);
                    Color badgeCol = s.Contested ? bomberCol : (isFriendly ? friendlyCol : enemyCol);
                    string sub = string.Create(CultureInfo.InvariantCulture,
                        $"FLY {(int)Math.Round(brg) % 360:000}° ({clk}h) · {distKm:0} km · {(s.Contested ? "Contested" : s.OwnerCoalition)}");
                    DrawOpsCard(canvas, font, bodyRect, ref y, padX, contentW, s.Name, sub, badgeCol, cardBg, rule, ink, muted, s.Lat, s.Lon, 65_000.0);
                }
            }

            if (targets is { Count: > 0 })
            {
                int shownTargets = 0;
                for (int i = 0; i < targets.Count && shownTargets < 10; i++)
                {
                    OnlineStaticTargetStatus t = targets[i];
                    if (t.Destroyed) continue;
                    bool isFriendly = playerCoalition.Length > 0
                        && string.Equals(t.OwnerCoalition, playerCoalition, StringComparison.OrdinalIgnoreCase);
                    if (isFriendly) continue;

                    vp.ComputeLegFromPlayer(0, 0, t.Lat, t.Lon, out double brg, out int clk, out double distKm, out _);
                    string sub = string.Create(CultureInfo.InvariantCulture,
                        $"FLY {(int)Math.Round(brg) % 360:000}° ({clk}h) · {distKm:0} km · {t.Kind} {t.HealthPercent}%");
                    DrawOpsCard(canvas, font, bodyRect, ref y, padX, contentW, t.Name, sub, enemyCol, cardBg, rule, ink, muted, t.Lat, t.Lon, 35_000.0);
                    shownTargets++;
                }
            }

            if (tasks is { Count: > 0 })
            {
                for (int i = 0; i < tasks.Count; i++)
                {
                    OnlineDynamicTaskSlot tk = tasks[i];
                    if ((OnlineTaskStatus)tk.Status != OnlineTaskStatus.Active && !tk.RevealedByRecon) continue;
                    vp.ComputeLegFromPlayer(0, 0, tk.Lat, tk.Lon, out double brg, out int clk, out double distKm, out _);
                    string title = LocalizationService.Catalog.ContainsKey(tk.TitleKey) ? LocalizationService.Tr(tk.TitleKey) : tk.TitleKey;
                    string sub = string.Create(CultureInfo.InvariantCulture,
                        $"FLY {(int)Math.Round(brg) % 360:000}° ({clk}h) · {distKm:0} km · {tk.ProgressPercent}%");
                    DrawOpsCard(canvas, font, bodyRect, ref y, padX, contentW, title, sub, accent, cardBg, rule, ink, muted, tk.Lat, tk.Lon, 45_000.0);
                }
            }
        }

        RadioOpsContentHeight = MathF.Max(0.0f, (y - startY) + 12.0f);
    }

    private void DrawOpsCard(
        Control canvas, Font font, Rect2 bodyRect, ref float y,
        float padX, float contentW, string title, string sub,
        Color stripCol, Color cardBg, Color rule, Color ink, Color muted,
        double lat, double lon, double focusHalfM)
    {
        const float h = 34.0f;
        Rect2 rect = new(bodyRect.Position.X + padX, y, contentW, h);
        if (y >= bodyRect.Position.Y && y + h <= bodyRect.End.Y)
        {
            canvas.DrawRect(rect, cardBg);
            canvas.DrawRect(new Rect2(rect.Position.X, rect.Position.Y, 3.0f, h), stripCol);
            canvas.DrawRect(rect, rule, filled: false, width: 1.0f);
            canvas.DrawString(font, new Vector2(rect.Position.X + 8.0f, y + 14.0f), title, HorizontalAlignment.Left, contentW - 14.0f, 11, ink);
            canvas.DrawString(font, new Vector2(rect.Position.X + 8.0f, y + 28.0f), sub, HorizontalAlignment.Left, contentW - 14.0f, 9, muted);

            if (_focusRowCount < MaxFocusRows)
            {
                Rect2 clipped = rect.Intersection(bodyRect);
                if (clipped.Size.Y > 4.0f)
                {
                    _focusRows[_focusRowCount++] = new NavDrawerFocusRow(clipped, lat, lon, true, focusHalfM);
                }
            }
        }
        y += h + 4.0f;
    }

    /// <summary>
    /// Draws a crisp floating Pictogram Inspector Tooltip near the hovered map symbol
    /// showing its vector swatch, localized symbol title, plain-language explanation,
    /// instance metadata, and live player-relative bearing/clock/distance/ETE.
    /// </summary>
    public void DrawHoverTooltip(
        Control canvas,
        Font font,
        Rect2 boundsRect,
        Vector2 cursorPos,
        in NavHitTarget hit,
        NavigationChartViewportModel vp,
        NavigationChartRenderer renderer,
        in KneeboardPalette pal)
    {
        NavLegendItem item = NavigationChartLegendCatalog.Get(hit.Pictogram);
        string symTitle = TrOrFallback(item.TitleKey, hit.Pictogram.ToString());
        string symDesc = TrOrFallback(item.DescriptionKey, string.Empty);

        string headerLine = !string.IsNullOrWhiteSpace(hit.Title)
            && !string.Equals(hit.Title, symTitle, StringComparison.OrdinalIgnoreCase)
            ? $"{hit.Title}  [{symTitle}]"
            : symTitle;

        string legLine = string.Empty;
        if (hit.Pictogram != NavPictogramKind.Ownship && hit.Pictogram != NavPictogramKind.WindBarb)
        {
            vp.ComputeLegFromPlayer(hit.WorldEastM, hit.WorldNorthM, hit.WorldLatDeg, hit.WorldLonDeg,
                out double brg, out int clk, out double distKm, out double eteS);
            string eteStr = NavigationChartRenderer.FormatEte(eteS);
            string fromPrefix = TrOrFallback("navmap.cursor.from_you", "From you");
            legLine = eteStr.Length > 0
                ? string.Create(CultureInfo.InvariantCulture, $"{fromPrefix}: FLY {(int)Math.Round(brg) % 360:000}° ({clk}h) · {distKm:0.1} km · ETE {eteStr}")
                : string.Create(CultureInfo.InvariantCulture, $"{fromPrefix}: FLY {(int)Math.Round(brg) % 360:000}° ({clk}h) · {distKm:0.1} km");
        }

        const float tipW = 286.0f;
        float textW = tipW - 44.0f;
        int descLines = Math.Min(3, EstimateWrappedLines(font, symDesc, 10, textW));
        float tipH = 26.0f + descLines * 13.0f
            + (string.IsNullOrWhiteSpace(hit.Detail) ? 0.0f : 14.0f)
            + (legLine.Length > 0 ? 15.0f : 0.0f) + 8.0f;

        float x = cursorPos.X + 16.0f;
        float y = cursorPos.Y + 14.0f;
        if (x + tipW > boundsRect.End.X - 6.0f) x = cursorPos.X - tipW - 14.0f;
        if (y + tipH > boundsRect.End.Y - 6.0f) y = cursorPos.Y - tipH - 10.0f;
        x = Math.Clamp(x, boundsRect.Position.X + 6.0f, MathF.Max(boundsRect.Position.X + 6.0f, boundsRect.End.X - tipW - 6.0f));
        y = Math.Clamp(y, boundsRect.Position.Y + 6.0f, MathF.Max(boundsRect.Position.Y + 6.0f, boundsRect.End.Y - tipH - 6.0f));

        Color bg = NavigationChartRenderer.ToColor(pal.BezelBackground);
        bg.A = 0.96f;
        Color border = NavigationChartRenderer.ToColor(pal.HeaderAccent);
        Color ink = NavigationChartRenderer.ToColor(pal.HeaderText);
        Color muted = NavigationChartRenderer.ToColor(pal.HeaderSubtext);
        Color swatchBg = NavigationChartRenderer.ToColor(pal.HeaderBackground);
        swatchBg.A = 0.95f;

        Rect2 box = new(x, y, tipW, tipH);
        canvas.DrawRect(box, bg);
        canvas.DrawRect(box, border, filled: false, width: 1.3f);

        Rect2 sw = new(x + 8.0f, y + 8.0f, 26.0f, 24.0f);
        canvas.DrawRect(sw, swatchBg);
        canvas.DrawRect(sw, NavigationChartRenderer.ToColor(pal.InnerRule), filled: false, width: 1.0f);
        renderer.DrawPictogramSwatch(canvas, sw.GetCenter(), hit.Pictogram, in pal);

        float tx = x + 40.0f;
        float cy = y + 18.0f;
        canvas.DrawString(font, new Vector2(tx, cy), headerLine, HorizontalAlignment.Left, textW, 11, ink);
        cy += 14.0f;

        if (!string.IsNullOrWhiteSpace(hit.Detail))
        {
            canvas.DrawString(font, new Vector2(tx, cy), hit.Detail, HorizontalAlignment.Left, textW, 10, border);
            cy += 14.0f;
        }

        if (symDesc.Length > 0)
        {
            cy += DrawWrappedText(canvas, font, symDesc, new Vector2(tx, cy), textW, 10, 13.0f, muted, 3) * 13.0f;
        }

        if (legLine.Length > 0)
        {
            canvas.DrawString(font, new Vector2(x + 8.0f, y + tipH - 7.0f), legLine, HorizontalAlignment.Left, tipW - 16.0f, 10, ink);
        }
    }

    private static string TrOrFallback(string key, string fallback) =>
        LocalizationService.Catalog.ContainsKey(key) ? LocalizationService.Tr(key) : fallback;

    private static int EstimateWrappedLines(Font font, string text, int fontSize, float maxWidth)
    {
        if (string.IsNullOrWhiteSpace(text) || maxWidth <= 10.0f) return 0;
        float total = font.GetStringSize(text, HorizontalAlignment.Left, -1.0f, fontSize).X;
        return Math.Clamp((int)MathF.Ceiling(total / MathF.Max(20.0f, maxWidth * 0.90f)), 1, 5);
    }

    private static int DrawWrappedText(
        Control canvas, Font font, string text, Vector2 startPos,
        float maxWidth, int fontSize, float lineHeight, Color color, int maxLines)
    {
        if (string.IsNullOrWhiteSpace(text)) return 0;
        ReadOnlySpan<char> span = text.AsSpan();
        int line = 0;
        int idx = 0;

        while (idx < span.Length && line < maxLines)
        {
            while (idx < span.Length && span[idx] == ' ') idx++;
            if (idx >= span.Length) break;

            int end = idx;
            int lastSpace = -1;
            while (end < span.Length)
            {
                if (span[end] == ' ') lastSpace = end;
                int len = end - idx + 1;
                string candidate = text.Substring(idx, len);
                if (font.GetStringSize(candidate, HorizontalAlignment.Left, -1.0f, fontSize).X > maxWidth)
                {
                    if (lastSpace > idx && line < maxLines - 1)
                    {
                        end = lastSpace;
                    }
                    else if (len > 1)
                    {
                        end--;
                    }
                    break;
                }
                end++;
            }

            if (end <= idx) end = Math.Min(span.Length, idx + 1);
            string segment = text.Substring(idx, end - idx).TrimEnd();
            if (line == maxLines - 1 && end < span.Length && segment.Length > 3)
            {
                segment = segment.Substring(0, segment.Length - 2).TrimEnd() + "..";
            }

            canvas.DrawString(font, new Vector2(startPos.X, startPos.Y + line * lineHeight),
                segment, HorizontalAlignment.Left, maxWidth, fontSize, color);
            line++;
            idx = end;
        }

        return line;
    }
}
