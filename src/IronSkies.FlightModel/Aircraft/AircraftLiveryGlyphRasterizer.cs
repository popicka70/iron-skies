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
    public const double PortV0 = 0.0;
    public const double PortV1 = 200.0 / 512.0;
    public const double StarboardV0 = 200.0 / 512.0;
    public const double StarboardV1 = 400.0 / 512.0;
    public const double FinV0 = 400.0 / 512.0;
    public const double FinV1 = 1.0;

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
        double zSpan = System.Math.Max(0.5, p.ImmatZMax - p.ImmatZMin);
        double insigniaU = System.Math.Clamp((p.FuseZ - p.ImmatZMin) / zSpan, 0.25, 0.75);
        double insigniaHalfU = System.Math.Clamp((p.FuseSize * 0.56) / zSpan, 0.06, 0.16);

        // Leading slot sits forward of the national insignia (smaller Z -> smaller U on port, larger U on starboard).
        double portLeadMaxU = System.Math.Max(0.08, insigniaU - insigniaHalfU - 0.025);
        double portLeadMinU = 0.04;
        double portLeadCenterU = 0.5 * (portLeadMinU + portLeadMaxU);
        double leadMaxWidthPx = System.Math.Max(70.0, (portLeadMaxU - portLeadMinU) * StripWidth);

        // Trailing slot sits cleanly between the national insignia and the aft theatre band.
        double portTrailMinU = System.Math.Min(0.76, insigniaU + insigniaHalfU + 0.022);
        double portTrailMaxU = 0.79;
        double portTrailCenterU = 0.5 * (portTrailMinU + portTrailMaxU);
        double trailMaxWidthPx = System.Math.Max(70.0, (portTrailMaxU - portTrailMinU) * StripWidth);

        // Vertical center inside fuselage strip aligns with fuselage insignia height (FuseY).
        double ySpan = System.Math.Max(0.25, p.ImmatYMax - p.ImmatYMin);
        double centerVFrac = System.Math.Clamp((p.ImmatYMax - p.FuseY) / ySpan, 0.25, 0.75);

        // Port side (top band): u increases nose->tail.
        double portCy = PortBandY0 + centerVFrac * PortBandHeight;
        if (lead.Length > 0)
        {
            DrawStringToMask(
                fillMask, lead,
                portLeadCenterU * StripWidth, portCy,
                maxWidthPx: leadMaxWidthPx,
                targetHeightPx: 126.0,
                minY: PortBandY0 + 6, maxY: PortBandY0 + PortBandHeight - 6);
        }

        if (trail.Length > 0)
        {
            double trailH = IsSymbolOnly(trail) ? 88.0 : (trail.Length >= 3 ? 86.0 : 98.0);
            DrawStringToMask(
                fillMask, trail,
                portTrailCenterU * StripWidth, portCy,
                maxWidthPx: trailMaxWidthPx,
                targetHeightPx: trailH,
                minY: PortBandY0 + 6, maxY: PortBandY0 + PortBandHeight - 6);
        }

        // Starboard side (middle band): u increases tail->nose so digits read LEFT-TO-RIGHT naturally!
        double stbdCy = StarboardBandY0 + centerVFrac * StarboardBandHeight;
        if (lead.Length > 0)
        {
            DrawStringToMask(
                fillMask, lead,
                (1.0 - portLeadCenterU) * StripWidth, stbdCy,
                maxWidthPx: leadMaxWidthPx,
                targetHeightPx: 126.0,
                minY: StarboardBandY0 + 6, maxY: StarboardBandY0 + StarboardBandHeight - 6);
        }

        if (trail.Length > 0)
        {
            double trailH = IsSymbolOnly(trail) ? 88.0 : (trail.Length >= 3 ? 86.0 : 98.0);
            DrawStringToMask(
                fillMask, trail,
                (1.0 - portTrailCenterU) * StripWidth, stbdCy,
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
            double finCy = FinBandY0 + FinBandHeight * 0.5;
            DrawStringToMask(
                fillMask, fin,
                StripWidth * 0.5, finCy,
                maxWidthPx: StripWidth * 0.86,
                targetHeightPx: 72.0,
                minY: FinBandY0 + 6, maxY: StripHeight - 6);

            // Fin Werknummer uses matte black or off-white contrasting stencil with subtle 1 px outline.
            LiveryColorRgb finFill = LiveryColorRgb.Black;
            LiveryColorRgb finOut = LiveryColorRgb.White;
            if (resolved.Camouflage.Id.Contains("night", StringComparison.Ordinal)
                || string.Equals(resolved.Camouflage.Pattern, "night_bomber", StringComparison.Ordinal))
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
        double centerX,
        double centerY,
        double maxWidthPx,
        double targetHeightPx,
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
            double symW = System.Math.Min(maxWidthPx * 0.82, targetHeightPx * 1.45);
            double symH = targetHeightPx;
            DrawTacticalSymbol(mask, text[0], centerX - symW * 0.5, centerY - symH * 0.5, symW, symH, minY, maxY);
            return;
        }

        double glyphAspect = 0.62;
        double spacingFrac = 0.18;
        double totalAspect = n * glyphAspect + (n - 1) * spacingFrac;
        double h = System.Math.Min(targetHeightPx, maxWidthPx / System.Math.Max(0.5, totalAspect));
        h = System.Math.Clamp(h, 24.0, targetHeightPx);
        double w = h * glyphAspect;
        double gap = h * spacingFrac;
        double totalW = n * w + (n - 1) * gap;
        double startX = centerX - totalW * 0.5;
        double topY = centerY - h * 0.5;
        double stroke = System.Math.Max(4.5, h * 0.175);

        for (int i = 0; i < n; i++)
        {
            char ch = text[i];
            double gx = startX + i * (w + gap);
            if (ch != ' ')
            {
                DrawGlyph(mask, ch, gx, topY, w, h, stroke, minY, maxY);
            }
        }
    }

    private static void DrawTacticalSymbol(
        byte[] mask, char sym, double x0, double y0, double w, double h, int minY, int maxY)
    {
        double cx = x0 + w * 0.5;
        double cy = y0 + h * 0.5;
        switch (sym)
        {
            case '-':
                // II. Gruppe horizontal tactical bar
                FillCapsule(mask, x0 + w * 0.06, cy, x0 + w * 0.94, cy, h * 0.145, minY, maxY);
                break;
            case '+':
                // III. Gruppe upright tactical cross
                double arm = System.Math.Min(w, h) * 0.44;
                double r = System.Math.Min(w, h) * 0.125;
                FillCapsule(mask, cx - arm, cy, cx + arm, cy, r, minY, maxY);
                FillCapsule(mask, cx, cy - arm, cx, cy + arm, r, minY, maxY);
                break;
            case '~':
                // IV. / III. Gruppe sinuous wavy bar
                const int steps = 24;
                double waveR = h * 0.12;
                double prevX = x0 + w * 0.05;
                double prevY = cy;
                for (int s = 1; s <= steps; s++)
                {
                    double t = s / (double)steps;
                    double nx = x0 + w * (0.05 + 0.90 * t);
                    double ny = cy + DeterministicMath.Sin(t * 2.0 * System.Math.PI) * (h * 0.22);
                    FillCapsule(mask, prevX, prevY, nx, ny, waveR, minY, maxY);
                    prevX = nx;
                    prevY = ny;
                }

                break;
            case '<':
                // Geschwaderstab chevron pointing toward nose
                double chevR = h * 0.115;
                FillCapsule(mask, x0 + w * 0.85, y0 + h * 0.10, x0 + w * 0.12, cy, chevR, minY, maxY);
                FillCapsule(mask, x0 + w * 0.12, cy, x0 + w * 0.85, y0 + h * 0.90, chevR, minY, maxY);
                break;
        }
    }

    private static void DrawGlyph(
        byte[] mask, char ch, double x0, double y0, double w, double h, double stroke, int minY, int maxY)
    {
        double r = stroke * 0.5;
        double xL = x0 + r;
        double xR = x0 + w - r;
        double xM = x0 + w * 0.5;
        double yT = y0 + r;
        double yB = y0 + h - r;
        double yM = y0 + h * 0.5;
        double c = System.Math.Min(w, h) * 0.18;

        void Seg(double ax, double ay, double bx, double by) =>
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
                Seg(xL + w * 0.08, yT + h * 0.22, xM, yT);
                Seg(xL + w * 0.12, yB, xR - w * 0.12, yB);
                break;
            case '2':
                Seg(xL, yT + c, xL + c, yT);
                Seg(xL + c, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.3);
                Seg(xR, yM - c * 0.3, xL, yB);
                Seg(xL, yB, xR, yB);
                break;
            case '3':
                Seg(xL, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.5);
                Seg(xR, yM - c * 0.5, xM - w * 0.06, yM);
                Seg(xM - w * 0.06, yM, xR, yM + c * 0.5);
                Seg(xR, yM + c * 0.5, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL, yB);
                break;
            case '4':
                Seg(xR - w * 0.18, yT, xR - w * 0.18, yB);
                Seg(xR - w * 0.18, yT, xL, yM + h * 0.14);
                Seg(xL, yM + h * 0.14, xR, yM + h * 0.14);
                break;
            case '5':
                Seg(xR, yT, xL, yT);
                Seg(xL, yT, xL, yM - h * 0.04);
                Seg(xL, yM - h * 0.04, xR - c, yM - h * 0.04);
                Seg(xR - c, yM - h * 0.04, xR, yM + c * 0.7);
                Seg(xR, yM + c * 0.7, xR, yB - c);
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
                Seg(xR, yB - c, xR, yM + c * 0.5);
                Seg(xR, yM + c * 0.5, xR - c, yM);
                Seg(xR - c, yM, xL, yM);
                break;
            case '7':
                Seg(xL, yT, xR, yT);
                Seg(xR, yT, xL + w * 0.30, yB);
                break;
            case '8':
                Seg(xL + c, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.4);
                Seg(xR, yM - c * 0.4, xR - c, yM);
                Seg(xR - c, yM, xL + c, yM);
                Seg(xL + c, yM, xL, yM - c * 0.4);
                Seg(xL, yM - c * 0.4, xL, yT + c);
                Seg(xL, yT + c, xL + c, yT);
                Seg(xR - c, yM, xR, yM + c * 0.4);
                Seg(xR, yM + c * 0.4, xR, yB - c);
                Seg(xR, yB - c, xR - c, yB);
                Seg(xR - c, yB, xL + c, yB);
                Seg(xL + c, yB, xL, yB - c);
                Seg(xL, yB - c, xL, yM + c * 0.4);
                Seg(xL, yM + c * 0.4, xL + c, yM);
                break;
            case '9':
                Seg(xR, yM, xL + c, yM);
                Seg(xL + c, yM, xL, yM - c * 0.6);
                Seg(xL, yM - c * 0.6, xL, yT + c);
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
                Seg(xL + w * 0.18, yM + h * 0.14, xR - w * 0.18, yM + h * 0.14);
                break;
            case 'B':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR - c, yT);
                Seg(xR - c, yT, xR, yT + c);
                Seg(xR, yT + c, xR, yM - c * 0.4);
                Seg(xR, yM - c * 0.4, xR - c, yM);
                Seg(xL, yM, xR - c, yM);
                Seg(xR - c, yM, xR, yM + c * 0.4);
                Seg(xR, yM + c * 0.4, xR, yB - c);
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
                Seg(xL, yT, xR - c * 1.3, yT);
                Seg(xR - c * 1.3, yT, xR, yT + c * 1.3);
                Seg(xR, yT + c * 1.3, xR, yB - c * 1.3);
                Seg(xR, yB - c * 1.3, xR - c * 1.3, yB);
                Seg(xL, yB, xR - c * 1.3, yB);
                break;
            case 'E':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR, yT);
                Seg(xL, yM, xR - w * 0.16, yM);
                Seg(xL, yB, xR, yB);
                break;
            case 'F':
                Seg(xL, yT, xL, yB);
                Seg(xL, yT, xR, yT);
                Seg(xL, yM, xR - w * 0.16, yM);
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
                Seg(xL + w * 0.15, yT, xR - w * 0.15, yT);
                Seg(xL + w * 0.15, yB, xR - w * 0.15, yB);
                break;
            case 'J':
                Seg(xL + w * 0.15, yT, xR, yT);
                Seg(xR - w * 0.12, yT, xR - w * 0.12, yB - c);
                Seg(xR - w * 0.12, yB - c, xR - w * 0.12 - c, yB);
                Seg(xR - w * 0.12 - c, yB, xL + c, yB);
                Seg(xL + c, yB, xL, yB - c);
                break;
            case 'K':
                Seg(xL, yT, xL, yB);
                Seg(xR, yT, xL, yM + h * 0.04);
                Seg(xL + w * 0.28, yM - h * 0.04, xR, yB);
                break;
            case 'L':
                Seg(xL, yT, xL, yB);
                Seg(xL, yB, xR, yB);
                break;
            case 'M':
                Seg(xL, yB, xL, yT);
                Seg(xL, yT, xM, yM + h * 0.08);
                Seg(xM, yM + h * 0.08, xR, yT);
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
                Seg(xR, yT + c, xR, yM - c * 0.3);
                Seg(xR, yM - c * 0.3, xR - c, yM + h * 0.04);
                Seg(xL, yM + h * 0.04, xR - c, yM + h * 0.04);
                break;
            case 'Q':
                DrawGlyph(mask, '0', x0, y0, w, h, stroke, minY, maxY);
                Seg(xM + w * 0.05, yM + h * 0.14, xR, yB);
                break;
            case 'R':
                DrawGlyph(mask, 'P', x0, y0, w, h, stroke, minY, maxY);
                Seg(xM + w * 0.02, yM + h * 0.04, xR, yB);
                break;
            case 'S':
                Seg(xR, yT + c, xR - c, yT);
                Seg(xR - c, yT, xL + c, yT);
                Seg(xL + c, yT, xL, yT + c);
                Seg(xL, yT + c, xL, yM - c * 0.5);
                Seg(xL, yM - c * 0.5, xL + c, yM);
                Seg(xL + c, yM, xR - c, yM);
                Seg(xR - c, yM, xR, yM + c * 0.5);
                Seg(xR, yM + c * 0.5, xR, yB - c);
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
                Seg(xL, yT, xL + w * 0.24, yB);
                Seg(xL + w * 0.24, yB, xM, yM);
                Seg(xM, yM, xR - w * 0.24, yB);
                Seg(xR - w * 0.24, yB, xR, yT);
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
                Seg(xL + w * 0.08, yM, xR - w * 0.08, yM);
                break;
            case '+':
                Seg(xL + w * 0.08, yM, xR - w * 0.08, yM);
                Seg(xM, yM - w * 0.42, xM, yM + w * 0.42);
                break;
            case '.':
                FillCapsule(mask, xM, yB - r * 0.4, xM, yB - r * 0.4, r * 1.05, minY, maxY);
                break;
            case '<':
                Seg(xR, yT + h * 0.14, xL, yM);
                Seg(xL, yM, xR, yB - h * 0.14);
                break;
            case '~':
                Seg(xL, yM, xL + w * 0.33, yM - h * 0.18);
                Seg(xL + w * 0.33, yM - h * 0.18, xR - w * 0.33, yM + h * 0.18);
                Seg(xR - w * 0.33, yM + h * 0.18, xR, yM);
                break;
        }
    }

    private static void FillCapsule(
        byte[] mask, double ax, double ay, double bx, double by, double radius, int minY, int maxY)
    {
        double pad = radius + 1.5;
        int xStart = System.Math.Max(0, (int)System.Math.Floor(System.Math.Min(ax, bx) - pad));
        int xEnd = System.Math.Min(StripWidth - 1, (int)System.Math.Ceiling(System.Math.Max(ax, bx) + pad));
        int yStart = System.Math.Max(minY, (int)System.Math.Floor(System.Math.Min(ay, by) - pad));
        int yEnd = System.Math.Min(maxY, (int)System.Math.Ceiling(System.Math.Max(ay, by) + pad));

        double dx = bx - ax;
        double dy = by - ay;
        double lenSq = dx * dx + dy * dy;

        for (int y = yStart; y <= yEnd; y++)
        {
            int row = y * StripWidth;
            double py = y + 0.5;
            for (int x = xStart; x <= xEnd; x++)
            {
                double px = x + 0.5;
                double t = lenSq > 1e-6
                    ? System.Math.Clamp(((px - ax) * dx + (py - ay) * dy) / lenSq, 0.0, 1.0)
                    : 0.0;
                double cx = ax + dx * t;
                double cy = ay + dy * t;
                double dist = DeterministicMath.Sqrt((px - cx) * (px - cx) + (py - cy) * (py - cy));
                double cov = System.Math.Clamp(radius + 0.65 - dist, 0.0, 1.0);
                if (cov > 0.0)
                {
                    byte v = (byte)System.Math.Clamp((int)System.Math.Round(cov * 255.0), 0, 255);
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
                    double t = fillA / 255.0;
                    rgba[idx] = (byte)System.Math.Round(orR + (fr - orR) * t);
                    rgba[idx + 1] = (byte)System.Math.Round(orG + (fg - orG) * t);
                    rgba[idx + 2] = (byte)System.Math.Round(orB + (fb - orB) * t);
                    rgba[idx + 3] = outA;
                }
            }
        }
    }
}
