using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Pure deterministic C# vector/block WW2 stencil glyph rasterizer (ADR-0073 / Spec 0178).
/// Produces a 1024x512 RGBA8 strip containing:
///   - y in [0, 200):   Port fuselage side (left-to-right nose-to-tail)
///   - y in [200, 400): Starboard fuselage side (left-to-right tail-to-nose, zero mirroring!)
///   - y in [400, 512): Vertical fin Werknummer / serial (left-to-right on both sides)
/// Zero external font dependencies and bit-identical across Linux and Windows.
/// </summary>
public static class AircraftLiveryGlyphRasterizer
{
    public const int StripWidth = 1024;
    public const int StripHeight = 512;

    public const int PortBandY0 = 0;
    public const int PortBandHeight = 200;
    public const int StarboardBandY0 = 200;
    public const int StarboardBandHeight = 200;
    public const int FinBandY0 = 400;
    public const int FinBandHeight = 112;

    // Normalized strip-V bounds exported for shader sampling consistency.
    public const float PortV0 = 0.0f;
    public const float PortV1 = 200.0f / 512.0f;
    public const float StarboardV0 = 200.0f / 512.0f;
    public const float StarboardV1 = 400.0f / 512.0f;
    public const float FinV0 = 400.0f / 512.0f;
    public const float FinV1 = 1.0f;

    /// <summary>
    /// Rasterizes the resolved livery's fuselage tactical markings and fin serial into a
    /// freshly allocated <c>StripWidth * StripHeight * 4</c> RGBA8 buffer.
    /// Returns <see langword="false"/> if there is no text/symbol ink to draw.
    /// </summary>
    public static bool TryRasterize(ResolvedAircraftLivery resolved, out byte[] rgba)
    {
        string lead = resolved.LeadingText;
        string trail = resolved.TrailingText;
        string fin = resolved.FinSerial;
        if (lead.Length == 0 && trail.Length == 0 && fin.Length == 0)
        {
            rgba = Array.Empty<byte>();
            return false;
        }

        rgba = new byte[StripWidth * StripHeight * 4];
        byte[] fillMask = new byte[StripWidth * StripHeight];

        // Compute horizontal centers relative to fuselage insignia position inside [ImmatZMin, ImmatZMax].
        AircraftLiveryPlacement p = resolved.Placement;
        float zSpan = System.Math.Max(0.5f, p.ImmatZMax - p.ImmatZMin);
        float insigniaU = System.Math.Clamp((p.FuseZ - p.ImmatZMin) / zSpan, 0.25f, 0.75f);
        float insigniaHalfU = System.Math.Clamp((p.FuseSize * 0.56f) / zSpan, 0.06f, 0.16f);

        // Leading slot sits forward of the national insignia (smaller Z -> smaller U on port, larger U on starboard).
        float portLeadMaxU = System.Math.Max(0.08f, insigniaU - insigniaHalfU - 0.025f);
        float portLeadMinU = 0.04f;
        float portLeadCenterU = 0.5f * (portLeadMinU + portLeadMaxU);
        float leadMaxWidthPx = System.Math.Max(70.0f, (portLeadMaxU - portLeadMinU) * StripWidth);

        // Trailing slot sits cleanly between the national insignia and the aft theatre band.
        float portTrailMinU = System.Math.Min(0.76f, insigniaU + insigniaHalfU + 0.022f);
        float portTrailMaxU = 0.79f;
        float portTrailCenterU = 0.5f * (portTrailMinU + portTrailMaxU);
        float trailMaxWidthPx = System.Math.Max(70.0f, (portTrailMaxU - portTrailMinU) * StripWidth);

        // Vertical center inside fuselage strip aligns with fuselage insignia height (FuseY).
        float ySpan = System.Math.Max(0.25f, p.ImmatYMax - p.ImmatYMin);
        float centerVFrac = System.Math.Clamp((p.ImmatYMax - p.FuseY) / ySpan, 0.25f, 0.75f);

        // Port side (top band): u increases nose->tail.
        float portCy = PortBandY0 + centerVFrac * PortBandHeight;
        if (lead.Length > 0)
        {
            DrawStringToMask(
                fillMask, lead,
                portLeadCenterU * StripWidth, portCy,
                maxWidthPx: leadMaxWidthPx,
                targetHeightPx: 126.0f,
                minY: PortBandY0 + 6, maxY: PortBandY0 + PortBandHeight - 6);
        }

        if (trail.Length > 0)
        {
            float trailH = IsSymbolOnly(trail) ? 88.0f : (trail.Length >= 3 ? 86.0f : 98.0f);
            DrawStringToMask(
                fillMask, trail,
                portTrailCenterU * StripWidth, portCy,
                maxWidthPx: trailMaxWidthPx,
                targetHeightPx: trailH,
                minY: PortBandY0 + 6, maxY: PortBandY0 + PortBandHeight - 6);
        }

        // Starboard side (middle band): u increases tail->nose so digits read LEFT-TO-RIGHT naturally!
        float stbdCy = StarboardBandY0 + centerVFrac * StarboardBandHeight;
        if (lead.Length > 0)
        {
            DrawStringToMask(
                fillMask, lead,
                (1.0f - portLeadCenterU) * StripWidth, stbdCy,
                maxWidthPx: leadMaxWidthPx,
                targetHeightPx: 126.0f,
                minY: StarboardBandY0 + 6, maxY: StarboardBandY0 + StarboardBandHeight - 6);
        }

        if (trail.Length > 0)
        {
            float trailH = IsSymbolOnly(trail) ? 88.0f : (trail.Length >= 3 ? 86.0f : 98.0f);
            DrawStringToMask(
                fillMask, trail,
                (1.0f - portTrailCenterU) * StripWidth, stbdCy,
                maxWidthPx: trailMaxWidthPx,
                targetHeightPx: trailH,
                minY: StarboardBandY0 + 6, maxY: StarboardBandY0 + StarboardBandHeight - 6);
        }

        // Compose fuselage bands with crisp outline if configured.
        ComposeBand(
            rgba, fillMask,
            y0: PortBandY0, y1: StarboardBandY0 + StarboardBandHeight,
            fillColor: resolved.TextColor,
            outlineColor: resolved.OutlineColor,
            outlineRadiusPx: resolved.OutlineWidthPx);

        // Fin serial / Werknummer (bottom band): crisp matte stencil numerals, thin dark shadow/no heavy outline.
        if (fin.Length > 0)
        {
            float finCy = FinBandY0 + FinBandHeight * 0.5f;
            DrawStringToMask(
                fillMask, fin,
                StripWidth * 0.5f, finCy,
                maxWidthPx: StripWidth * 0.86f,
                targetHeightPx: 72.0f,
                minY: FinBandY0 + 6, maxY: StripHeight - 6);

            // Fin Werknummer uses matte black or off-white contrasting stencil with subtle 1 px outline.
            LiveryColorRgb finFill = LiveryColorRgb.Black;
            LiveryColorRgb finOut = LiveryColorRgb.White;
            if (resolved.Camouflage.Id.StartsWith("night-", StringComparison.Ordinal))
            {
                finFill = LiveryColorRgb.White;
                finOut = LiveryColorRgb.Black;
            }

            ComposeBand(
                rgba, fillMask,
                y0: FinBandY0, y1: StripHeight,
                fillColor: finFill,
                outlineColor: finOut,
                outlineRadiusPx: 1);
        }

        return true;
    }

    private static bool IsSymbolOnly(string text) =>
        text.Length == 1 && text[0] is '-' or '~' or '+' or '<';

    private static void DrawStringToMask(
        byte[] mask,
        string text,
        float centerX,
        float centerY,
        float maxWidthPx,
        float targetHeightPx,
        int minY,
        int maxY)
    {
        int n = text.Length;
        if (n == 0)
        {
            return;
        }

        // Special full-width tactical Gruppe symbols ('-' bar, '~' wave, '+' cross, '<' chevron).
        if (n == 1 && text[0] is '-' or '~' or '+' or '<')
        {
            float symW = System.Math.Min(maxWidthPx * 0.82f, targetHeightPx * 1.45f);
            float symH = targetHeightPx;
            DrawTacticalSymbol(mask, text[0], centerX - symW * 0.5f, centerY - symH * 0.5f, symW, symH, minY, maxY);
            return;
        }

        float glyphAspect = 0.62f;
        float spacingFrac = 0.18f;
        float totalAspect = n * glyphAspect + (n - 1) * spacingFrac;
        float h = System.Math.Min(targetHeightPx, maxWidthPx / System.Math.Max(0.5f, totalAspect));
        h = System.Math.Clamp(h, 24.0f, targetHeightPx);
        float w = h * glyphAspect;
        float gap = h * spacingFrac;
        float totalW = n * w + (n - 1) * gap;
        float startX = centerX - totalW * 0.5f;
        float topY = centerY - h * 0.5f;
        float stroke = System.Math.Max(4.5f, h * 0.175f);

        for (int i = 0; i < n; i++)
        {
            char ch = text[i];
            float gx = startX + i * (w + gap);
            if (ch != ' ')
            {
                DrawGlyph(mask, ch, gx, topY, w, h, stroke, minY, maxY);
            }
        }
    }

    private static void DrawTacticalSymbol(
        byte[] mask, char sym, float x0, float y0, float w, float h, int minY, int maxY)
    {
        float cx = x0 + w * 0.5f;
        float cy = y0 + h * 0.5f;
        switch (sym)
        {
            case '-':
                // II. Gruppe horizontal tactical bar
                FillCapsule(mask, x0 + w * 0.06f, cy, x0 + w * 0.94f, cy, h * 0.145f, minY, maxY);
                break;
            case '+':
                // III. Gruppe upright tactical cross
                float arm = System.Math.Min(w, h) * 0.44f;
                float r = System.Math.Min(w, h) * 0.125f;
                FillCapsule(mask, cx - arm, cy, cx + arm, cy, r, minY, maxY);
                FillCapsule(mask, cx, cy - arm, cx, cy + arm, r, minY, maxY);
                break;
            case '~':
                // IV. / III. Gruppe sinuous wavy bar
                const int steps = 24;
                float waveR = h * 0.12f;
                float prevX = x0 + w * 0.05f;
                float prevY = cy;
                for (int s = 1; s <= steps; s++)
                {
                    float t = s / (float)steps;
                    float nx = x0 + w * (0.05f + 0.90f * t);
                    float ny = cy + (float)DeterministicMath.Sin(t * 2.0 * System.Math.PI) * (h * 0.22f);
                    FillCapsule(mask, prevX, prevY, nx, ny, waveR, minY, maxY);
                    prevX = nx;
                    prevY = ny;
                }

                break;
            case '<':
                // Geschwaderstab chevron pointing toward nose
                float chevR = h * 0.115f;
                FillCapsule(mask, x0 + w * 0.85f, y0 + h * 0.10f, x0 + w * 0.12f, cy, chevR, minY, maxY);
                FillCapsule(mask, x0 + w * 0.12f, cy, x0 + w * 0.85f, y0 + h * 0.90f, chevR, minY, maxY);
                break;
        }
    }

    private static void DrawGlyph(
        byte[] mask, char ch, float x0, float y0, float w, float h, float stroke, int minY, int maxY)
    {
        float r = stroke * 0.5f;
        float xL = x0 + r;
        float xR = x0 + w - r;
        float xM = x0 + w * 0.5f;
        float yT = y0 + r;
        float yB = y0 + h - r;
        float yM = y0 + h * 0.5f;
        float c = System.Math.Min(w, h) * 0.18f;

        void Seg(float ax, float ay, float bx, float by) =>
            FillCapsule(mask, ax, ay, bx, by, r, minY, maxY);

        switch (ch)
        {
            case '0':
                Seg(xL + c, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL + c, yB);
                Seg(xL + c, yB, xL, yB - c);
                Seg(xL, yB - c, xL, yT + c);
                Seg(xL, yT + c, xL + c, yT);
                break;
            case '1':
                Seg(xM, yT, xM, yB);
                Seg(xL + w * 0.08f, yT + h * 0.22f, xM, yT);
                Seg(xL + w * 0.12f, yB, xR - w * 0.12f, yB);
                break;
            case '2':
                Seg(xL, yT + c, xL + c, yT);
                Seg(xL + c, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.3f);
                Seg(xR, yM - c * 0.3f, xL, yB);
                Seg(xL, yB, xR, yB);
                break;
            case '3':
                Seg(xL, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.5f);
                Seg(xR, yM - c * 0.5f, xM - w * 0.06f, yM);
                Seg(xM - w * 0.06f, yM, xR, yM + c * 0.5f);
                Seg(xR, yM + c * 0.5f, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL, yB);
                break;
            case '4':
                Seg(xR - w * 0.18f, yT, xR - w * 0.18f, yB);
                Seg(xR - w * 0.18f, yT, xL, yM + h * 0.14f);
                Seg(xL, yM + h * 0.14f, xR, yM + h * 0.14f);
                break;
            case '5':
                Seg(xR, yT, xL, yT);
                Seg(xL, yT, xL, yM - h * 0.04f);
                Seg(xL, yM - h * 0.04f, xR - c, yM - h * 0.04f);
                Seg(xR - c, yM - h * 0.04f, xR, yM + c * 0.7f);
                Seg(xR, yM + c * 0.7f, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL, yB);
                break;
            case '6':
                Seg(xR - c, yT, xL + c, yT);
                Seg(xL + c, yT, xL, yT + c);
                Seg(xL, yT + c, xL, yB - c);
                Seg(xL, yB - c, xL + c, yB);
                Seg(xL + c, yB, xR - c, yB);
                Seg(xR - c, yB, xR, yB - c);
                Seg(xR, yB - c, xR, yM + c * 0.5f);
                Seg(xR, yM + c * 0.5f, xR - c, yM);
                Seg(xR - c, yM, xL, yM);
                break;
            case '7':
                Seg(xL, yT, xR, yT);
                Seg(xR, yT, xL + w * 0.30f, yB);
                break;
            case '8':
                Seg(xL + c, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.4f);
                Seg(xR, yM - c * 0.4f, xR - c, yM);
                Seg(xR - c, yM, xL + c, yM);
                Seg(xL + c, yM, xL, yM - c * 0.4f);
                Seg(xL, yM - c * 0.4f, xL, yT + c);
                Seg(xL, yT + c, xL + c, yT);
                Seg(xR - c, yM, xR, yM + c * 0.4f);
                Seg(xR, yM + c * 0.4f, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL + c, yB);
                Seg(xL + c, yB, xL, yB - c);
                Seg(xL, yB - c, xL, yM + c * 0.4f);
                Seg(xL, yM + c * 0.4f, xL + c, yM);
                break;
            case '9':
                Seg(xR, yM, xL + c, yM);
                Seg(xL + c, yM, xL, yM - c * 0.6f);
                Seg(xL, yM - c * 0.6f, xL, yT + c);
                Seg(xL, yT + c, xL + c, yT);
                Seg(xL + c, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL + c, yB);
                break;
            case 'A':
                Seg(xL, yB, xM, yT);
                Seg(xM, yT, xR, yB);
                Seg(xL + w * 0.18f, yM + h * 0.14f, xR - w * 0.18f, yM + h * 0.14f);
                break;
            case 'B':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.4f);
                Seg(xR, yM - c * 0.4f, xR - c, yM);
                Seg(xL, yM, xR - c, yM);
                Seg(xR - c, yM, xR, yM + c * 0.4f);
                Seg(xR, yM + c * 0.4f, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xL, yB, xR - c, yB);
                break;
            case 'C':
                Seg(xR, yT + c, xR - c, yT);
                Seg(xR - c, yT, xL + c, yT);
                Seg(xL + c, yT, xL, yT + c);
                Seg(xL, yT + c, xL, yB - c);
                Seg(xL, yB - c, xL + c, yB);
                Seg(xL + c, yB, xR - c, yB);
                Seg(xR - c, yB, xR, yB - c);
                break;
            case 'D':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR - c * 1.3f, yT);
                Seg(xR - c * 1.3f, yT, xR, yT + c * 1.3f);
                Seg(xR, yT + c * 1.3f, xR, yB - c * 1.3f);
                Seg(xR, yB - c * 1.3f, xR - c * 1.3f, yB);
                Seg(xL, yB, xR - c * 1.3f, yB);
                break;
            case 'E':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR, yT);
                Seg(xL, yM, xR - w * 0.16f, yM);
                Seg(xL, yB, xR, yB);
                break;
            case 'F':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR, yT);
                Seg(xL, yM, xR - w * 0.16f, yM);
                break;
            case 'G':
                Seg(xR, yT + c, xR - c, yT);
                Seg(xR - c, yT, xL + c, yT);
                Seg(xL + c, yT, xL, yT + c);
                Seg(xL, yT + c, xL, yB - c);
                Seg(xL, yB - c, xL + c, yB);
                Seg(xL + c, yB, xR - c, yB);
                Seg(xR - c, yB, xR, yB - c);
                Seg(xR, yB - c, xR, yM);
                Seg(xM, yM, xR, yM);
                break;
            case 'H':
                Seg(xL, yT, xL, yB);
                Seg(xR, yT, xR, yB);
                Seg(xL, yM, xR, yM);
                break;
            case 'I':
                Seg(xM, yT, xM, yB);
                Seg(xL + w * 0.15f, yT, xR - w * 0.15f, yT);
                Seg(xL + w * 0.15f, yB, xR - w * 0.15f, yB);
                break;
            case 'J':
                Seg(xL + w * 0.15f, yT, xR, yT);
                Seg(xR - w * 0.12f, yT, xR - w * 0.12f, yB - c);
                Seg(xR - w * 0.12f, yB - c, xR - w * 0.12f - c, yB);
                Seg(xR - w * 0.12f - c, yB, xL + c, yB);
                Seg(xL + c, yB, xL, yB - c);
                break;
            case 'K':
                Seg(xL, yT, xL, yB);
                Seg(xR, yT, xL, yM + h * 0.04f);
                Seg(xL + w * 0.28f, yM - h * 0.04f, xR, yB);
                break;
            case 'L':
                Seg(xL, yT, xL, yB);
                Seg(xL, yB, xR, yB);
                break;
            case 'M':
                Seg(xL, yB, xL, yT);
                Seg(xL, yT, xM, yM + h * 0.08f);
                Seg(xM, yM + h * 0.08f, xR, yT);
                Seg(xR, yT, xR, yB);
                break;
            case 'N':
                Seg(xL, yB, xL, yT);
                Seg(xL, yT, xR, yB);
                Seg(xR, yB, xR, yT);
                break;
            case 'O':
                DrawGlyph(mask, '0', x0, y0, w, h, stroke, minY, maxY);
                break;
            case 'P':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.3f);
                Seg(xR, yM - c * 0.3f, xR - c, yM + h * 0.04f);
                Seg(xL, yM + h * 0.04f, xR - c, yM + h * 0.04f);
                break;
            case 'Q':
                DrawGlyph(mask, '0', x0, y0, w, h, stroke, minY, maxY);
                Seg(xM + w * 0.05f, yM + h * 0.14f, xR, yB);
                break;
            case 'R':
                DrawGlyph(mask, 'P', x0, y0, w, h, stroke, minY, maxY);
                Seg(xM + w * 0.02f, yM + h * 0.04f, xR, yB);
                break;
            case 'S':
                Seg(xR, yT + c, xR - c, yT);
                Seg(xR - c, yT, xL + c, yT);
                Seg(xL + c, yT, xL, yT + c);
                Seg(xL, yT + c, xL, yM - c * 0.5f);
                Seg(xL, yM - c * 0.5f, xL + c, yM);
                Seg(xL + c, yM, xR - c, yM);
                Seg(xR - c, yM, xR, yM + c * 0.5f);
                Seg(xR, yM + c * 0.5f, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL + c, yB);
                Seg(xL + c, yB, xL, yB - c);
                break;
            case 'T':
                Seg(xL, yT, xR, yT);
                Seg(xM, yT, xM, yB);
                break;
            case 'U':
                Seg(xL, yT, xL, yB - c);
                Seg(xL, yB - c, xL + c, yB);
                Seg(xL + c, yB, xR - c, yB);
                Seg(xR - c, yB, xR, yB - c);
                Seg(xR, yB - c, xR, yT);
                break;
            case 'V':
                Seg(xL, yT, xM, yB);
                Seg(xM, yB, xR, yT);
                break;
            case 'W':
                Seg(xL, yT, xL + w * 0.24f, yB);
                Seg(xL + w * 0.24f, yB, xM, yM);
                Seg(xM, yM, xR - w * 0.24f, yB);
                Seg(xR - w * 0.24f, yB, xR, yT);
                break;
            case 'X':
                Seg(xL, yT, xR, yB);
                Seg(xR, yT, xL, yB);
                break;
            case 'Y':
                Seg(xL, yT, xM, yM);
                Seg(xR, yT, xM, yM);
                Seg(xM, yM, xM, yB);
                break;
            case 'Z':
                Seg(xL, yT, xR, yT);
                Seg(xR, yT, xL, yB);
                Seg(xL, yB, xR, yB);
                break;
            case '-':
                Seg(xL + w * 0.08f, yM, xR - w * 0.08f, yM);
                break;
            case '+':
                Seg(xL + w * 0.08f, yM, xR - w * 0.08f, yM);
                Seg(xM, yM - w * 0.42f, xM, yM + w * 0.42f);
                break;
            case '.':
                FillCapsule(mask, xM, yB - r * 0.4f, xM, yB - r * 0.4f, r * 1.05f, minY, maxY);
                break;
            case '<':
                Seg(xR, yT + h * 0.14f, xL, yM);
                Seg(xL, yM, xR, yB - h * 0.14f);
                break;
            case '~':
                Seg(xL, yM, xL + w * 0.33f, yM - h * 0.18f);
                Seg(xL + w * 0.33f, yM - h * 0.18f, xR - w * 0.33f, yM + h * 0.18f);
                Seg(xR - w * 0.33f, yM + h * 0.18f, xR, yM);
                break;
        }
    }

    private static void FillCapsule(
        byte[] mask, float ax, float ay, float bx, float by, float radius, int minY, int maxY)
    {
        float pad = radius + 1.5f;
        int xStart = System.Math.Max(0, (int)System.Math.Floor(System.Math.Min(ax, bx) - pad));
        int xEnd = System.Math.Min(StripWidth - 1, (int)System.Math.Ceiling(System.Math.Max(ax, bx) + pad));
        int yStart = System.Math.Max(minY, (int)System.Math.Floor(System.Math.Min(ay, by) - pad));
        int yEnd = System.Math.Min(maxY, (int)System.Math.Ceiling(System.Math.Max(ay, by) + pad));

        float dx = bx - ax;
        float dy = by - ay;
        float lenSq = dx * dx + dy * dy;

        for (int y = yStart; y <= yEnd; y++)
        {
            int row = y * StripWidth;
            float py = y + 0.5f;
            for (int x = xStart; x <= xEnd; x++)
            {
                float px = x + 0.5f;
                float t = lenSq > 1e-6f
                    ? System.Math.Clamp(((px - ax) * dx + (py - ay) * dy) / lenSq, 0.0f, 1.0f)
                    : 0.0f;
                float cx = ax + dx * t;
                float cy = ay + dy * t;
                float dist = (float)DeterministicMath.Sqrt((px - cx) * (px - cx) + (py - cy) * (py - cy));
                float cov = System.Math.Clamp(radius + 0.65f - dist, 0.0f, 1.0f);
                if (cov > 0.0f)
                {
                    byte v = (byte)System.Math.Clamp((int)System.Math.Round(cov * 255.0f), 0, 255);
                    if (v > mask[row + x])
                    {
                        mask[row + x] = v;
                    }
                }
            }
        }
    }

    private static void ComposeBand(
        byte[] rgba,
        byte[] fillMask,
        int y0,
        int y1,
        LiveryColorRgb fillColor,
        LiveryColorRgb outlineColor,
        int outlineRadiusPx)
    {
        byte fr = fillColor.RByte;
        byte fg = fillColor.GByte;
        byte fb = fillColor.BByte;
        byte orR = outlineColor.RByte;
        byte orG = outlineColor.GByte;
        byte orB = outlineColor.BByte;
        int r2 = outlineRadiusPx * outlineRadiusPx;

        for (int y = y0; y < y1; y++)
        {
            int row = y * StripWidth;
            for (int x = 0; x < StripWidth; x++)
            {
                byte fillA = fillMask[row + x];
                byte outA = fillA;
                if (outlineRadiusPx > 0 && fillA < 255)
                {
                    int ky0 = System.Math.Max(y0, y - outlineRadiusPx);
                    int ky1 = System.Math.Min(y1 - 1, y + outlineRadiusPx);
                    int kx0 = System.Math.Max(0, x - outlineRadiusPx);
                    int kx1 = System.Math.Min(StripWidth - 1, x + outlineRadiusPx);
                    for (int ky = ky0; ky <= ky1 && outA < 255; ky++)
                    {
                        int dy = ky - y;
                        int dy2 = dy * dy;
                        int krow = ky * StripWidth;
                        for (int kx = kx0; kx <= kx1; kx++)
                        {
                            int dx = kx - x;
                            if (dx * dx + dy2 <= r2)
                            {
                                byte sample = fillMask[krow + kx];
                                if (sample > outA)
                                {
                                    outA = sample;
                                }
                            }
                        }
                    }
                }

                if (outA == 0)
                {
                    continue;
                }

                int idx = (row + x) * 4;
                if (fillA == 255 || outlineRadiusPx <= 0)
                {
                    rgba[idx] = fr;
                    rgba[idx + 1] = fg;
                    rgba[idx + 2] = fb;
                    rgba[idx + 3] = fillA;
                }
                else
                {
                    float t = fillA / 255.0f;
                    rgba[idx] = (byte)System.Math.Round(orR + (fr - orR) * t);
                    rgba[idx + 1] = (byte)System.Math.Round(orG + (fg - orG) * t);
                    rgba[idx + 2] = (byte)System.Math.Round(orB + (fb - orB) * t);
                    rgba[idx + 3] = outA;
                }
            }
        }
    }
}
