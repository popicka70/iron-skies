using System;
using System.Globalization;
using System.Text;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Procedural Canvas2D multi-strip telemetry graph panel in the upper-right HUD quadrant.
/// Displays 18 s (180 samples @ 10 Hz) scrolling traces for IAS &amp; V/S, AoA &amp; Normal Load,
/// Pitch/Roll/Yaw rates, and Frame Time / GC Pause / Active Chunks with crisp gridlines,
/// labeled reference lines (1 G, 0 deg AoA, 16.7 ms), numeric current/min/max/P95 readouts,
/// and zero per-frame heap allocations during steady drawing.
/// </summary>
public sealed partial class HudTelemetryGraphPanel : Control
{
    private const float PanelWidth = 396.0f;
    private const float PanelHeight = 396.0f;
    private const float MarginPx = 18.0f;
    private const float HeaderHeight = 22.0f;
    private const float StripStartY = 26.0f;
    private const float StripStrideY = 92.0f;
    private const float PlotX = 8.0f;
    private const float PlotWidth = 380.0f;
    private const float PlotOffsetY = 16.0f;
    private const float PlotHeight = 68.0f;

    private Color _bgColor = new(0.03f, 0.045f, 0.055f, 0.80f);
    private Color _cellBgColor = new(0.045f, 0.062f, 0.075f, 0.86f);
    private Color _borderColor = new(0.26f, 0.36f, 0.33f, 0.90f);
    private Color _dividerColor = new(0.20f, 0.28f, 0.26f, 0.65f);
    private Color _gridColor = new(0.15f, 0.22f, 0.21f, 0.55f);
    private Color _textColor = new(0.90f, 0.94f, 0.88f);
    private Color _mutedColor = new(0.62f, 0.70f, 0.66f);
    private Color _normalColor = new(0.32f, 0.86f, 0.48f);
    private Color _cautionColor = new(0.98f, 0.76f, 0.22f);
    private Color _dangerColor = new(0.98f, 0.28f, 0.24f);
    private Color _iasColor = new(0.36f, 0.80f, 0.98f);
    private Color _vsColor = new(0.34f, 0.86f, 0.52f);
    private Color _aoaColor = new(0.98f, 0.76f, 0.22f);
    private Color _loadColor = new(0.42f, 0.92f, 0.66f);
    private Color _rollColor = new(0.36f, 0.80f, 0.98f);
    private Color _pitchColor = new(0.98f, 0.74f, 0.24f);
    private Color _yawColor = new(0.74f, 0.56f, 0.98f);
    private Color _frameColor = new(0.58f, 0.92f, 0.36f);
    private Color _gcColor = new(0.98f, 0.36f, 0.30f);
    private Color _chunksColor = new(0.46f, 0.64f, 0.84f);
    private Color _refVsColor = new(0.34f, 0.86f, 0.52f, 0.48f);
    private Color _refAoaColor = new(0.98f, 0.76f, 0.22f, 0.48f);
    private Color _refLoadColor = new(0.42f, 0.92f, 0.66f, 0.52f);
    private Color _refRatesColor = new(0.62f, 0.70f, 0.66f, 0.45f);
    private Color _refBudgetColor = new(0.98f, 0.52f, 0.24f, 0.72f);
    private ColorVisionMode _colorVisionMode = ColorVisionMode.Default;
    private bool _hudHighContrast;
    private bool _accessibilityInitialized;

    private readonly TelemetryGraphModel _model = new();
    private readonly Vector2[][] _tracePoints;
    private readonly int[] _traceCounts = new int[TelemetryGraphModel.ChannelCount];
    private readonly StringBuilder _sb = new(64);
    private Font _font = null!;

    private bool _hasSnapshot;
    private float _cachedScale = -1.0f;
    private Vector2 _cachedViewport = new(-1.0f, -1.0f);

    private string _iasText = "IAS 0kt (0..0)";
    private string _vsText = "V/S +0 (-0..+0) fpm";
    private string _aoaText = "AoA +0.0° (0..0)";
    private string _loadText = "LOAD 1.00G (1.0..1.0)";
    private string _rollRateText = "P +0";
    private string _pitchRateText = "Q +0";
    private string _yawRateText = "R +0°/s";
    private string _ratesRangeText = "[-15..+15°/s]";
    private string _frameText = "FRM 0.0ms (0..0 P95 0.0)";
    private string _gcChunksText = "GC 0.0ms  CHK 0";
    private string _chunksBadgeText = "CHK 0";

    private string _iasMaxAxis = "80";
    private string _iasMinAxis = "0";
    private string _vsMaxAxis = "+500";
    private string _vsMinAxis = "-500";
    private string _aoaMaxAxis = "+10°";
    private string _aoaMinAxis = "-4°";
    private string _loadMaxAxis = "2.5g";
    private string _loadMinAxis = "0.0g";
    private string _ratesMaxAxis = "+15";
    private string _ratesMinAxis = "-15";
    private string _frameMaxAxis = "25ms";
    private string _chunksMaxAxis = "100";

    private int _qIasCur = int.MinValue;
    private int _qIasMin = int.MinValue;
    private int _qIasMax = int.MinValue;
    private int _qVsCur = int.MinValue;
    private int _qVsMin = int.MinValue;
    private int _qVsMax = int.MinValue;
    private int _qAoaCur = int.MinValue;
    private int _qAoaMin = int.MinValue;
    private int _qAoaMax = int.MinValue;
    private int _qLoadCur = int.MinValue;
    private int _qLoadMin = int.MinValue;
    private int _qLoadMax = int.MinValue;
    private int _qRoll = int.MinValue;
    private int _qPitch = int.MinValue;
    private int _qYaw = int.MinValue;
    private int _qRateRange = int.MinValue;
    private int _qFrameCur = int.MinValue;
    private int _qFrameMin = int.MinValue;
    private int _qFrameMax = int.MinValue;
    private int _qFrameP95 = int.MinValue;
    private int _qGcCur = int.MinValue;
    private int _qChunksCur = int.MinValue;

    private int _qIasAxisMin = int.MinValue;
    private int _qIasAxisMax = int.MinValue;
    private int _qVsAxisMax = int.MinValue;
    private int _qAoaAxisMin = int.MinValue;
    private int _qAoaAxisMax = int.MinValue;
    private int _qLoadAxisMin = int.MinValue;
    private int _qLoadAxisMax = int.MinValue;
    private int _qFrameAxisMax = int.MinValue;
    private int _qChunksAxisMax = int.MinValue;

    private float _vsZeroY;
    private float _aoaZeroY;
    private float _loadOneGY;
    private float _ratesZeroY;
    private float _frameBudgetY;
    private bool _showVsZero;
    private bool _showAoaZero;
    private bool _showLoadOneG;
    private bool _showRatesZero;
    private bool _showFrameBudget;
    private Color _headerAccent = new(0.36f, 0.80f, 0.98f);
    private Color _frameLabelColor = new(0.58f, 0.92f, 0.36f);

    public HudTelemetryGraphPanel()
    {
        _tracePoints = new Vector2[TelemetryGraphModel.ChannelCount][];
        for (int i = 0; i < TelemetryGraphModel.ChannelCount; i++)
        {
            _tracePoints[i] = new Vector2[TelemetryGraphModel.DefaultCapacity];
        }
    }

    public TelemetryGraphModel Model => _model;

    public override void _Ready()
    {
        MouseFilter = MouseFilterEnum.Ignore;
        _font = ThemeDB.FallbackFont;
        Size = new Vector2(PanelWidth, PanelHeight);
        Visible = false;
    }

    public void Reset()
    {
        _model.Clear();
        Array.Clear(_traceCounts, 0, _traceCounts.Length);
        ResetQuantizedCache();
        _cachedScale = -1.0f;
        if (Visible)
        {
            QueueRedraw();
        }
    }

    /// <summary>
    /// Appends one 10 Hz telemetry sample into the ring buffer without heap allocations,
    /// and updates the precomputed Canvas2D buffers when the panel is visible.
    /// </summary>
    public void SyncFrom(
        AircraftState state,
        in FlightTelemetry telemetry,
        in FrameTimingSample timing,
        float hudScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode = ColorVisionMode.Default,
        bool hudHighContrast = false)
    {
        _model.PushSample(state, in telemetry, in timing);
        if (!Visible)
        {
            return;
        }

        RefreshPresentation(hudScale, viewportSize, colorVisionMode, hudHighContrast);
    }

    public bool ApplyAccessibility(ColorVisionMode mode, bool highContrast)
    {
        if (_accessibilityInitialized && _colorVisionMode == mode && _hudHighContrast == highContrast)
        {
            return false;
        }

        _accessibilityInitialized = true;
        _colorVisionMode = mode;
        _hudHighContrast = highContrast;

        AccessibilityPalette p = AccessibilityModel.PaletteFor(mode);
        float bgAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.80, highContrast);
        float cellAlpha = (float)AccessibilityModel.ComputeBackdropAlpha(0.86, highContrast);
        float borderAlpha = (float)AccessibilityModel.ComputeBorderAlpha(0.90, highContrast);

        _bgColor = UiAccessibility.ToColor(p.PanelBackground, bgAlpha);
        _cellBgColor = highContrast
            ? new Color(0.020f, 0.030f, 0.040f, cellAlpha)
            : new Color(0.045f, 0.062f, 0.075f, cellAlpha);
        _borderColor = UiAccessibility.ToColor(p.PanelBorder, borderAlpha);
        _dividerColor = UiAccessibility.ToColor(p.PanelBorder, highContrast ? 0.88f : 0.65f);
        _gridColor = new Color(0.15f, 0.22f, 0.21f, highContrast ? 0.72f : 0.55f);
        _textColor = highContrast ? new Color(0.98f, 0.99f, 0.98f) : UiAccessibility.ToColor(p.TextPrimary);
        _mutedColor = highContrast ? new Color(0.82f, 0.88f, 0.84f) : UiAccessibility.ToColor(p.TextMuted);
        _normalColor = UiAccessibility.ToColor(p.Friendly);
        _cautionColor = UiAccessibility.ToColor(p.Caution);
        _dangerColor = UiAccessibility.ToColor(p.Danger);

        _iasColor = UiAccessibility.ToColor(p.Accent);
        _vsColor = UiAccessibility.ToColor(p.Friendly);
        _aoaColor = UiAccessibility.ToColor(p.Caution);
        _loadColor = UiAccessibility.ToColor(p.Horizon);
        _rollColor = UiAccessibility.ToColor(p.Accent);
        _pitchColor = UiAccessibility.ToColor(p.Caution);
        _yawColor = mode == ColorVisionMode.Default
            ? new Color(0.74f, 0.56f, 0.98f)
            : UiAccessibility.ToColor(p.Hostile);
        _frameColor = UiAccessibility.ToColor(p.Friendly);
        _gcColor = UiAccessibility.ToColor(p.Danger);
        _chunksColor = UiAccessibility.ToColor(p.Horizon);

        float refAlpha = highContrast ? 0.64f : 0.48f;
        _refVsColor = new Color(_vsColor.R, _vsColor.G, _vsColor.B, refAlpha);
        _refAoaColor = new Color(_aoaColor.R, _aoaColor.G, _aoaColor.B, refAlpha);
        _refLoadColor = new Color(_loadColor.R, _loadColor.G, _loadColor.B, refAlpha);
        _refRatesColor = new Color(_mutedColor.R, _mutedColor.G, _mutedColor.B, refAlpha);
        _refBudgetColor = new Color(_dangerColor.R, _dangerColor.G, _dangerColor.B, highContrast ? 0.84f : 0.72f);

        if (_hasSnapshot)
        {
            QueueRedraw();
        }

        return true;
    }

    /// <summary>
    /// Refreshes screen placement, polyline coordinates, and quantized label caches from
    /// the current ring buffer contents and requests a Canvas2D redraw.
    /// </summary>
    public void RefreshPresentation(
        float hudScale,
        Vector2 viewportSize,
        ColorVisionMode colorVisionMode = ColorVisionMode.Default,
        bool hudHighContrast = false)
    {
        ApplyAccessibility(colorVisionMode, hudHighContrast);
        UpdatePlacement(hudScale, viewportSize);
        if (_model.Count == 0)
        {
            Array.Clear(_traceCounts, 0, _traceCounts.Length);
            _hasSnapshot = true;
            QueueRedraw();
            return;
        }

        TelemetryAxisRange iasRange = _model.ComputeAutoRange(TelemetryChannel.AirspeedIasKt);
        TelemetryAxisRange vsRange = _model.ComputeAutoRange(TelemetryChannel.VerticalSpeedFpm);
        TelemetryAxisRange aoaRange = _model.ComputeAutoRange(TelemetryChannel.AoADeg);
        TelemetryAxisRange loadRange = _model.ComputeAutoRange(TelemetryChannel.LoadFactorG);
        TelemetryAxisRange ratesRange = _model.ComputeRatesAutoRange();
        TelemetryAxisRange frameRange = _model.ComputeFrameAndGcAutoRange();
        TelemetryAxisRange chunksRange = _model.ComputeAutoRange(TelemetryChannel.ActiveChunks);

        float plot0Y = StripStartY + 0.0f * StripStrideY + PlotOffsetY;
        float plot1Y = StripStartY + 1.0f * StripStrideY + PlotOffsetY;
        float plot2Y = StripStartY + 2.0f * StripStrideY + PlotOffsetY;
        float plot3Y = StripStartY + 3.0f * StripStrideY + PlotOffsetY;

        PopulateTrace(TelemetryChannel.AirspeedIasKt, iasRange, plot0Y);
        PopulateTrace(TelemetryChannel.VerticalSpeedFpm, vsRange, plot0Y);
        PopulateTrace(TelemetryChannel.AoADeg, aoaRange, plot1Y);
        PopulateTrace(TelemetryChannel.LoadFactorG, loadRange, plot1Y);
        PopulateTrace(TelemetryChannel.RollRateDegPerSec, ratesRange, plot2Y);
        PopulateTrace(TelemetryChannel.PitchRateDegPerSec, ratesRange, plot2Y);
        PopulateTrace(TelemetryChannel.YawRateDegPerSec, ratesRange, plot2Y);
        PopulateTrace(TelemetryChannel.FrameTimeMs, frameRange, plot3Y);
        PopulateTrace(TelemetryChannel.GcPauseMs, frameRange, plot3Y);
        PopulateTrace(TelemetryChannel.ActiveChunks, chunksRange, plot3Y);

        _showVsZero = TryMapY(0.0, vsRange, plot0Y, out _vsZeroY);
        _showAoaZero = TryMapY(0.0, aoaRange, plot1Y, out _aoaZeroY);
        _showLoadOneG = TryMapY(1.0, loadRange, plot1Y, out _loadOneGY);
        _showRatesZero = TryMapY(0.0, ratesRange, plot2Y, out _ratesZeroY);
        _showFrameBudget = TryMapY(TelemetryGraphModel.FrameBudget60FpsMs, frameRange, plot3Y, out _frameBudgetY);

        UpdateReadoutCaches(iasRange, vsRange, aoaRange, loadRange, ratesRange, frameRange, chunksRange);
        _hasSnapshot = true;
        QueueRedraw();
    }

    public override void _Draw()
    {
        if (!_hasSnapshot)
        {
            return;
        }

        // Card background, top status bar, and perimeter border
        DrawRect(new Rect2(0.0f, 0.0f, PanelWidth, PanelHeight), _bgColor);
        DrawRect(new Rect2(0.0f, 0.0f, PanelWidth, 2.0f), _headerAccent);
        DrawRect(new Rect2(0.5f, 0.5f, PanelWidth - 1.0f, PanelHeight - 1.0f),
            _borderColor, filled: false, width: 1.0f);

        // Header bar
        DrawString(_font, new Vector2(10.0f, 16.0f), "TELEMETRY",
            HorizontalAlignment.Left, -1, 11, _textColor);
        DrawString(_font, new Vector2(84.0f, 15.0f), "18s @ 10Hz",
            HorizontalAlignment.Left, -1, 9, _mutedColor);

        float badgeCursor = PanelWidth - 8.0f;
        badgeCursor -= DrawBadge(badgeCursor, 4.0f, "F10", _mutedColor) + 5.0f;
        DrawBadge(badgeCursor, 4.0f, _chunksBadgeText, _chunksColor);
        DrawLine(new Vector2(8.0f, HeaderHeight), new Vector2(PanelWidth - 8.0f, HeaderHeight),
            _dividerColor, 1.0f);

        // Strip 0: IAS (kt) & Vertical Speed (ft/min)
        DrawStripFrame(0, refLineA: _showVsZero, _vsZeroY, _refVsColor, "0 fpm", refLeft: false,
            refLineB: false, 0.0f, default, "", refBLeft: false);
        DrawString(_font, new Vector2(PlotX, StripStartY + 11.0f), _iasText,
            HorizontalAlignment.Left, -1, 9, _iasColor);
        DrawString(_font, new Vector2(PlotX, StripStartY + 11.0f), _vsText,
            HorizontalAlignment.Right, PlotWidth, 9, _vsColor);
        DrawAxisPair(0, _iasMaxAxis, _iasMinAxis, _iasColor, _vsMaxAxis, _vsMinAxis, _vsColor);
        DrawTrace(TelemetryChannel.VerticalSpeedFpm, _vsColor, 1.4f);
        DrawTrace(TelemetryChannel.AirspeedIasKt, _iasColor, 1.7f);

        // Strip 1: AoA (deg) & Normal Load (G)
        DrawStripFrame(1,
            refLineA: _showAoaZero, _aoaZeroY, _refAoaColor, "0 deg AoA", refLeft: true,
            refLineB: _showLoadOneG, _loadOneGY, _refLoadColor, "1 G", refBLeft: false);
        float s1Y = StripStartY + StripStrideY;
        DrawString(_font, new Vector2(PlotX, s1Y + 11.0f), _aoaText,
            HorizontalAlignment.Left, -1, 9, _aoaColor);
        DrawString(_font, new Vector2(PlotX, s1Y + 11.0f), _loadText,
            HorizontalAlignment.Right, PlotWidth, 9, _loadColor);
        DrawAxisPair(1, _aoaMaxAxis, _aoaMinAxis, _aoaColor, _loadMaxAxis, _loadMinAxis, _loadColor);
        DrawTrace(TelemetryChannel.AoADeg, _aoaColor, 1.5f);
        DrawTrace(TelemetryChannel.LoadFactorG, _loadColor, 1.6f);

        // Strip 2: Pitch / Roll / Yaw Rates (deg/s)
        DrawStripFrame(2, refLineA: _showRatesZero, _ratesZeroY, _refRatesColor, "0 deg/s", refLeft: true,
            refLineB: false, 0.0f, default, "", refBLeft: false);
        float s2Y = StripStartY + 2.0f * StripStrideY;
        DrawString(_font, new Vector2(PlotX, s2Y + 11.0f), _rollRateText,
            HorizontalAlignment.Left, -1, 9, _rollColor);
        DrawString(_font, new Vector2(PlotX + 66.0f, s2Y + 11.0f), _pitchRateText,
            HorizontalAlignment.Left, -1, 9, _pitchColor);
        DrawString(_font, new Vector2(PlotX + 132.0f, s2Y + 11.0f), _yawRateText,
            HorizontalAlignment.Left, -1, 9, _yawColor);
        DrawString(_font, new Vector2(PlotX, s2Y + 11.0f), _ratesRangeText,
            HorizontalAlignment.Right, PlotWidth, 9, _mutedColor);
        DrawAxisPair(2, _ratesMaxAxis, _ratesMinAxis, _mutedColor, null, null, _mutedColor);
        DrawTrace(TelemetryChannel.YawRateDegPerSec, _yawColor, 1.3f);
        DrawTrace(TelemetryChannel.RollRateDegPerSec, _rollColor, 1.4f);
        DrawTrace(TelemetryChannel.PitchRateDegPerSec, _pitchColor, 1.5f);

        // Strip 3: Frame Time (ms, 16.7 ms 60 FPS target) & GC Pause / Active Chunks
        DrawStripFrame(3, refLineA: _showFrameBudget, _frameBudgetY, _refBudgetColor, "16.7 ms", refLeft: true,
            refLineB: false, 0.0f, default, "", refBLeft: false);
        float s3Y = StripStartY + 3.0f * StripStrideY;
        DrawString(_font, new Vector2(PlotX, s3Y + 11.0f), _frameText,
            HorizontalAlignment.Left, -1, 9, _frameLabelColor);
        DrawString(_font, new Vector2(PlotX, s3Y + 11.0f), _gcChunksText,
            HorizontalAlignment.Right, PlotWidth, 9, _gcColor);
        DrawAxisPair(3, _frameMaxAxis, "0", _frameColor, _chunksMaxAxis, null, _chunksColor);
        DrawTrace(TelemetryChannel.ActiveChunks, _chunksColor, 1.2f);
        DrawTrace(TelemetryChannel.GcPauseMs, _gcColor, 1.5f);
        DrawTrace(TelemetryChannel.FrameTimeMs, _frameColor, 1.6f);
    }

    private void DrawStripFrame(
        int stripIndex,
        bool refLineA,
        float refAY,
        Color refAColor,
        string refALabel,
        bool refLeft,
        bool refLineB,
        float refBY,
        Color refBColor,
        string refBLabel,
        bool refBLeft)
    {
        float py = StripStartY + stripIndex * StripStrideY + PlotOffsetY;
        DrawRect(new Rect2(PlotX, py, PlotWidth, PlotHeight), _cellBgColor);
        DrawRect(new Rect2(PlotX + 0.5f, py + 0.5f, PlotWidth - 1.0f, PlotHeight - 1.0f),
            _dividerColor, filled: false, width: 1.0f);

        // Horizontal gridlines (25%, 50%, 75%)
        for (int i = 1; i <= 3; i++)
        {
            float gy = py + PlotHeight * (i * 0.25f);
            DrawLine(new Vector2(PlotX + 1.0f, gy), new Vector2(PlotX + PlotWidth - 1.0f, gy), _gridColor, 1.0f);
        }

        // Vertical time gridlines (3 s intervals across 18 s window)
        for (int i = 1; i < 6; i++)
        {
            float gx = PlotX + PlotWidth * (i / 6.0f);
            DrawLine(new Vector2(gx, py + 1.0f), new Vector2(gx, py + PlotHeight - 1.0f), _gridColor, 1.0f);
        }

        if (refLineA)
        {
            DrawDashedHorizontal(PlotX + 1.0f, PlotX + PlotWidth - 1.0f, refAY, refAColor);
            DrawReferenceTag(py, refAY, refALabel, refAColor, refLeft);
        }

        if (refLineB)
        {
            DrawDashedHorizontal(PlotX + 1.0f, PlotX + PlotWidth - 1.0f, refBY, refBColor);
            DrawReferenceTag(py, refBY, refBLabel, refBColor, refBLeft);
        }
    }

    private void DrawReferenceTag(float plotY, float lineY, string label, Color color, bool alignLeft)
    {
        float labelY = lineY - 3.0f;
        if (labelY < plotY + 10.0f)
        {
            labelY = lineY + 10.0f;
        }

        Color tagColor = new(color.R, color.G, color.B, 0.92f);
        if (alignLeft)
        {
            DrawString(_font, new Vector2(PlotX + 38.0f, labelY), label,
                HorizontalAlignment.Left, -1, 8, tagColor);
        }
        else
        {
            DrawString(_font, new Vector2(PlotX, labelY), label,
                HorizontalAlignment.Right, PlotWidth - 36.0f, 8, tagColor);
        }
    }

    private void DrawAxisPair(
        int stripIndex,
        string leftTop,
        string leftBottom,
        Color leftColor,
        string? rightTop,
        string? rightBottom,
        Color rightColor)
    {
        float py = StripStartY + stripIndex * StripStrideY + PlotOffsetY;
        Color lc = new(leftColor.R, leftColor.G, leftColor.B, 0.80f);
        DrawString(_font, new Vector2(PlotX + 4.0f, py + 10.0f), leftTop,
            HorizontalAlignment.Left, -1, 8, lc);
        DrawString(_font, new Vector2(PlotX + 4.0f, py + PlotHeight - 3.0f), leftBottom,
            HorizontalAlignment.Left, -1, 8, lc);

        Color rc = new(rightColor.R, rightColor.G, rightColor.B, 0.80f);
        if (rightTop is not null)
        {
            DrawString(_font, new Vector2(PlotX, py + 10.0f), rightTop,
                HorizontalAlignment.Right, PlotWidth - 4.0f, 8, rc);
        }

        if (rightBottom is not null)
        {
            DrawString(_font, new Vector2(PlotX, py + PlotHeight - 3.0f), rightBottom,
                HorizontalAlignment.Right, PlotWidth - 4.0f, 8, rc);
        }
    }

    private void DrawDashedHorizontal(float x0, float x1, float y, Color color)
    {
        const float dashLen = 6.0f;
        const float gapLen = 4.0f;
        float x = x0;
        while (x < x1)
        {
            float end = Math.Min(x1, x + dashLen);
            DrawLine(new Vector2(x, y), new Vector2(end, y), color, 1.0f);
            x += dashLen + gapLen;
        }
    }

    private void DrawTrace(TelemetryChannel channel, Color color, float width)
    {
        int ch = (int)channel;
        int count = _traceCounts[ch];
        if (count <= 0)
        {
            return;
        }

        Vector2[] pts = _tracePoints[ch];
        if (count == 1)
        {
            DrawCircle(pts[0], 1.5f, color);
            return;
        }

        for (int i = 0; i < count - 1; i++)
        {
            DrawLine(pts[i], pts[i + 1], color, width, true);
        }
    }

    private float DrawBadge(float rightEdgeX, float topY, string text, Color color)
    {
        float width = Math.Max(28.0f, text.Length * 6.0f + 10.0f);
        float x = rightEdgeX - width;
        DrawRect(new Rect2(x, topY, width, 14.0f), new Color(color.R, color.G, color.B, 0.18f));
        DrawRect(new Rect2(x + 0.5f, topY + 0.5f, width - 1.0f, 13.0f),
            color, filled: false, width: 1.0f);
        DrawString(_font, new Vector2(x, topY + 11.0f), text,
            HorizontalAlignment.Center, width, 9, color);
        return width;
    }

    private void PopulateTrace(TelemetryChannel channel, in TelemetryAxisRange range, float plotY)
    {
        int ch = (int)channel;
        int count = _model.Count;
        int cap = _model.Capacity;
        if (count > cap)
        {
            count = cap;
        }

        _traceCounts[ch] = count;
        if (count == 0)
        {
            return;
        }

        Vector2[] pts = _tracePoints[ch];
        float stepX = cap > 1 ? PlotWidth / (cap - 1) : 0.0f;
        double span = range.Max - range.Min;
        if (span <= 1e-9)
        {
            span = 1.0;
        }

        float usableH = PlotHeight - 4.0f;
        float bottomY = plotY + PlotHeight - 2.0f;

        for (int i = 0; i < count; i++)
        {
            double val = _model.GetSample(channel, i);
            double norm = Math.Clamp((val - range.Min) / span, 0.0, 1.0);
            int fromRight = (count - 1) - i;
            float px = PlotX + PlotWidth - fromRight * stepX;
            float py = bottomY - (float)norm * usableH;
            pts[i] = new Vector2(px, py);
        }
    }

    private static bool TryMapY(double value, in TelemetryAxisRange range, float plotY, out float y)
    {
        double span = range.Max - range.Min;
        if (span <= 1e-9 || value < range.Min || value > range.Max)
        {
            y = 0.0f;
            return false;
        }

        double norm = (value - range.Min) / span;
        y = plotY + PlotHeight - 2.0f - (float)norm * (PlotHeight - 4.0f);
        return true;
    }

    private void UpdateReadoutCaches(
        in TelemetryAxisRange iasRange,
        in TelemetryAxisRange vsRange,
        in TelemetryAxisRange aoaRange,
        in TelemetryAxisRange loadRange,
        in TelemetryAxisRange ratesRange,
        in TelemetryAxisRange frameRange,
        in TelemetryAxisRange chunksRange)
    {
        TelemetrySeriesStats ias = _model.GetStats(TelemetryChannel.AirspeedIasKt);
        TelemetrySeriesStats vs = _model.GetStats(TelemetryChannel.VerticalSpeedFpm);
        TelemetrySeriesStats aoa = _model.GetStats(TelemetryChannel.AoADeg);
        TelemetrySeriesStats load = _model.GetStats(TelemetryChannel.LoadFactorG);
        TelemetrySeriesStats roll = _model.GetStats(TelemetryChannel.RollRateDegPerSec);
        TelemetrySeriesStats pitch = _model.GetStats(TelemetryChannel.PitchRateDegPerSec);
        TelemetrySeriesStats yaw = _model.GetStats(TelemetryChannel.YawRateDegPerSec);
        TelemetrySeriesStats frame = _model.GetStats(TelemetryChannel.FrameTimeMs);
        TelemetrySeriesStats gc = _model.GetStats(TelemetryChannel.GcPauseMs);
        TelemetrySeriesStats chunks = _model.GetStats(TelemetryChannel.ActiveChunks);

        int qIasCur = (int)Math.Round(ias.Current);
        int qIasMin = (int)Math.Round(ias.Min);
        int qIasMax = (int)Math.Round(ias.Max);
        if (qIasCur != _qIasCur || qIasMin != _qIasMin || qIasMax != _qIasMax)
        {
            _qIasCur = qIasCur;
            _qIasMin = qIasMin;
            _qIasMax = qIasMax;
            _iasText = FormatIas(qIasCur, qIasMin, qIasMax);
        }

        int qVsCur = (int)Math.Round(vs.Current / 10.0) * 10;
        int qVsMin = (int)Math.Round(vs.Min / 10.0) * 10;
        int qVsMax = (int)Math.Round(vs.Max / 10.0) * 10;
        if (qVsCur != _qVsCur || qVsMin != _qVsMin || qVsMax != _qVsMax)
        {
            _qVsCur = qVsCur;
            _qVsMin = qVsMin;
            _qVsMax = qVsMax;
            _vsText = FormatVs(qVsCur, qVsMin, qVsMax);
        }

        int qAoaCur = (int)Math.Round(aoa.Current * 10.0);
        int qAoaMin = (int)Math.Round(aoa.Min * 10.0);
        int qAoaMax = (int)Math.Round(aoa.Max * 10.0);
        if (qAoaCur != _qAoaCur || qAoaMin != _qAoaMin || qAoaMax != _qAoaMax)
        {
            _qAoaCur = qAoaCur;
            _qAoaMin = qAoaMin;
            _qAoaMax = qAoaMax;
            _aoaText = FormatAoa(qAoaCur, qAoaMin, qAoaMax);
        }

        int qLoadCur = (int)Math.Round(load.Current * 100.0);
        int qLoadMin = (int)Math.Round(load.Min * 10.0);
        int qLoadMax = (int)Math.Round(load.Max * 10.0);
        if (qLoadCur != _qLoadCur || qLoadMin != _qLoadMin || qLoadMax != _qLoadMax)
        {
            _qLoadCur = qLoadCur;
            _qLoadMin = qLoadMin;
            _qLoadMax = qLoadMax;
            _loadText = FormatLoad(qLoadCur, qLoadMin, qLoadMax);
        }

        int qRoll = (int)Math.Round(roll.Current);
        if (qRoll != _qRoll)
        {
            _qRoll = qRoll;
            _rollRateText = FormatSignedPrefixInt("P ", qRoll, "");
        }

        int qPitch = (int)Math.Round(pitch.Current);
        if (qPitch != _qPitch)
        {
            _qPitch = qPitch;
            _pitchRateText = FormatSignedPrefixInt("Q ", qPitch, "");
        }

        int qYaw = (int)Math.Round(yaw.Current);
        if (qYaw != _qYaw)
        {
            _qYaw = qYaw;
            _yawRateText = FormatSignedPrefixInt("R ", qYaw, "°/s");
        }

        int qRateRange = (int)Math.Round(ratesRange.Max);
        if (qRateRange != _qRateRange)
        {
            _qRateRange = qRateRange;
            _ratesRangeText = FormatSymmetricRange(qRateRange, "°/s");
            _ratesMaxAxis = FormatSignedInt(qRateRange);
            _ratesMinAxis = FormatSignedInt(-qRateRange);
        }

        int qFrameCur = (int)Math.Round(frame.Current * 10.0);
        int qFrameMin = (int)Math.Round(frame.Min * 10.0);
        int qFrameMax = (int)Math.Round(frame.Max * 10.0);
        int qFrameP95 = (int)Math.Round(frame.P95 * 10.0);
        if (qFrameCur != _qFrameCur || qFrameMin != _qFrameMin
            || qFrameMax != _qFrameMax || qFrameP95 != _qFrameP95)
        {
            _qFrameCur = qFrameCur;
            _qFrameMin = qFrameMin;
            _qFrameMax = qFrameMax;
            _qFrameP95 = qFrameP95;
            _frameText = FormatFrame(qFrameCur, qFrameMin, qFrameMax, qFrameP95);
        }

        _frameLabelColor = frame.Current > 33.3 ? _dangerColor
            : frame.Current > TelemetryGraphModel.FrameBudget60FpsMs ? _cautionColor
            : _frameColor;
        _headerAccent = frame.P95 > 33.3 ? _dangerColor
            : frame.P95 > TelemetryGraphModel.FrameBudget60FpsMs ? _cautionColor
            : _iasColor;

        int qGcCur = (int)Math.Round(gc.Current * 10.0);
        int qChunksCur = (int)Math.Round(chunks.Current);
        if (qGcCur != _qGcCur || qChunksCur != _qChunksCur)
        {
            _qGcCur = qGcCur;
            _qChunksCur = qChunksCur;
            _gcChunksText = FormatGcChunks(qGcCur, qChunksCur);
            _chunksBadgeText = FormatIntPrefix("CHK ", qChunksCur);
        }

        int iasAxMin = (int)Math.Round(iasRange.Min);
        int iasAxMax = (int)Math.Round(iasRange.Max);
        if (iasAxMin != _qIasAxisMin || iasAxMax != _qIasAxisMax)
        {
            _qIasAxisMin = iasAxMin;
            _qIasAxisMax = iasAxMax;
            _iasMinAxis = FormatInt(iasAxMin);
            _iasMaxAxis = FormatInt(iasAxMax);
        }

        int vsAxMax = (int)Math.Round(vsRange.Max);
        if (vsAxMax != _qVsAxisMax)
        {
            _qVsAxisMax = vsAxMax;
            _vsMaxAxis = FormatSignedInt(vsAxMax);
            _vsMinAxis = FormatSignedInt(-vsAxMax);
        }

        int aoaAxMin = (int)Math.Round(aoaRange.Min);
        int aoaAxMax = (int)Math.Round(aoaRange.Max);
        if (aoaAxMin != _qAoaAxisMin || aoaAxMax != _qAoaAxisMax)
        {
            _qAoaAxisMin = aoaAxMin;
            _qAoaAxisMax = aoaAxMax;
            _aoaMinAxis = FormatSignedIntSuffix(aoaAxMin, "°");
            _aoaMaxAxis = FormatSignedIntSuffix(aoaAxMax, "°");
        }

        int loadAxMin = (int)Math.Round(loadRange.Min * 10.0);
        int loadAxMax = (int)Math.Round(loadRange.Max * 10.0);
        if (loadAxMin != _qLoadAxisMin || loadAxMax != _qLoadAxisMax)
        {
            _qLoadAxisMin = loadAxMin;
            _qLoadAxisMax = loadAxMax;
            _loadMinAxis = FormatTenths(loadAxMin, "g");
            _loadMaxAxis = FormatTenths(loadAxMax, "g");
        }

        int frameAxMax = (int)Math.Round(frameRange.Max);
        if (frameAxMax != _qFrameAxisMax)
        {
            _qFrameAxisMax = frameAxMax;
            _frameMaxAxis = FormatIntSuffix(frameAxMax, "ms");
        }

        int chunksAxMax = (int)Math.Round(chunksRange.Max);
        if (chunksAxMax != _qChunksAxisMax)
        {
            _qChunksAxisMax = chunksAxMax;
            _chunksMaxAxis = FormatInt(chunksAxMax);
        }
    }

    private void UpdatePlacement(float hudScale, Vector2 viewportSize)
    {
        float s = Mathf.Clamp(hudScale, 0.8f, 1.6f);
        if (Mathf.Abs(s - _cachedScale) < 0.001f && _cachedViewport == viewportSize)
        {
            return;
        }

        _cachedScale = s;
        _cachedViewport = viewportSize;
        Scale = new Vector2(s, s);
        Position = new Vector2(
            Mathf.Max(MarginPx, viewportSize.X - Size.X * s - MarginPx),
            MarginPx);
    }

    private void ResetQuantizedCache()
    {
        _hasSnapshot = false;
        _qIasCur = int.MinValue;
        _qIasMin = int.MinValue;
        _qIasMax = int.MinValue;
        _qVsCur = int.MinValue;
        _qVsMin = int.MinValue;
        _qVsMax = int.MinValue;
        _qAoaCur = int.MinValue;
        _qAoaMin = int.MinValue;
        _qAoaMax = int.MinValue;
        _qLoadCur = int.MinValue;
        _qLoadMin = int.MinValue;
        _qLoadMax = int.MinValue;
        _qRoll = int.MinValue;
        _qPitch = int.MinValue;
        _qYaw = int.MinValue;
        _qRateRange = int.MinValue;
        _qFrameCur = int.MinValue;
        _qFrameMin = int.MinValue;
        _qFrameMax = int.MinValue;
        _qFrameP95 = int.MinValue;
        _qGcCur = int.MinValue;
        _qChunksCur = int.MinValue;
        _qIasAxisMin = int.MinValue;
        _qIasAxisMax = int.MinValue;
        _qVsAxisMax = int.MinValue;
        _qAoaAxisMin = int.MinValue;
        _qAoaAxisMax = int.MinValue;
        _qLoadAxisMin = int.MinValue;
        _qLoadAxisMax = int.MinValue;
        _qFrameAxisMax = int.MinValue;
        _qChunksAxisMax = int.MinValue;
    }

    private string FormatIas(int cur, int min, int max)
    {
        _sb.Clear();
        _sb.Append("IAS ");
        AppendInt(_sb, cur);
        _sb.Append("kt (");
        AppendInt(_sb, min);
        _sb.Append("..");
        AppendInt(_sb, max);
        _sb.Append(')');
        return _sb.ToString();
    }

    private string FormatVs(int cur, int min, int max)
    {
        _sb.Clear();
        _sb.Append("V/S ");
        AppendSignedInt(_sb, cur);
        _sb.Append(" (");
        AppendSignedInt(_sb, min);
        _sb.Append("..");
        AppendSignedInt(_sb, max);
        _sb.Append(") fpm");
        return _sb.ToString();
    }

    private string FormatAoa(int curTenths, int minTenths, int maxTenths)
    {
        _sb.Clear();
        _sb.Append("AoA ");
        AppendSignedTenths(_sb, curTenths);
        _sb.Append("° (");
        AppendSignedTenths(_sb, minTenths);
        _sb.Append("..");
        AppendSignedTenths(_sb, maxTenths);
        _sb.Append(')');
        return _sb.ToString();
    }

    private string FormatLoad(int curHundredths, int minTenths, int maxTenths)
    {
        _sb.Clear();
        _sb.Append("LOAD ");
        AppendHundredths(_sb, curHundredths);
        _sb.Append("G (");
        AppendTenths(_sb, minTenths);
        _sb.Append("..");
        AppendTenths(_sb, maxTenths);
        _sb.Append(')');
        return _sb.ToString();
    }

    private string FormatFrame(int curTenths, int minTenths, int maxTenths, int p95Tenths)
    {
        _sb.Clear();
        _sb.Append("FRM ");
        AppendTenths(_sb, curTenths);
        _sb.Append("ms (");
        AppendTenths(_sb, minTenths);
        _sb.Append("..");
        AppendTenths(_sb, maxTenths);
        _sb.Append(" P95 ");
        AppendTenths(_sb, p95Tenths);
        _sb.Append(')');
        return _sb.ToString();
    }

    private string FormatGcChunks(int gcTenths, int chunks)
    {
        _sb.Clear();
        _sb.Append("GC ");
        AppendTenths(_sb, gcTenths);
        _sb.Append("ms  CHK ");
        AppendInt(_sb, chunks);
        return _sb.ToString();
    }

    private string FormatSymmetricRange(int absLimit, string suffix)
    {
        _sb.Clear();
        _sb.Append("[-");
        AppendInt(_sb, absLimit);
        _sb.Append("..+");
        AppendInt(_sb, absLimit);
        _sb.Append(suffix);
        _sb.Append(']');
        return _sb.ToString();
    }

    private string FormatSignedPrefixInt(string prefix, int value, string suffix)
    {
        _sb.Clear();
        _sb.Append(prefix);
        AppendSignedInt(_sb, value);
        _sb.Append(suffix);
        return _sb.ToString();
    }

    private string FormatInt(int value)
    {
        _sb.Clear();
        AppendInt(_sb, value);
        return _sb.ToString();
    }

    private string FormatIntPrefix(string prefix, int value)
    {
        _sb.Clear();
        _sb.Append(prefix);
        AppendInt(_sb, value);
        return _sb.ToString();
    }

    private string FormatIntSuffix(int value, string suffix)
    {
        _sb.Clear();
        AppendInt(_sb, value);
        _sb.Append(suffix);
        return _sb.ToString();
    }

    private string FormatSignedInt(int value)
    {
        _sb.Clear();
        AppendSignedInt(_sb, value);
        return _sb.ToString();
    }

    private string FormatSignedIntSuffix(int value, string suffix)
    {
        _sb.Clear();
        AppendSignedInt(_sb, value);
        _sb.Append(suffix);
        return _sb.ToString();
    }

    private string FormatTenths(int tenths, string suffix)
    {
        _sb.Clear();
        AppendTenths(_sb, tenths);
        _sb.Append(suffix);
        return _sb.ToString();
    }

    private static void AppendInt(StringBuilder sb, int value)
    {
        Span<char> buffer = stackalloc char[16];
        if (value.TryFormat(buffer, out int written, "0", CultureInfo.InvariantCulture))
        {
            sb.Append(buffer[..written]);
        }
    }

    private static void AppendSignedInt(StringBuilder sb, int value)
    {
        sb.Append(value >= 0 ? '+' : '-');
        AppendInt(sb, value >= 0 ? value : -value);
    }

    private static void AppendTenths(StringBuilder sb, int tenths)
    {
        if (tenths < 0)
        {
            sb.Append('-');
            tenths = -tenths;
        }

        AppendInt(sb, tenths / 10);
        sb.Append('.');
        AppendInt(sb, tenths % 10);
    }

    private static void AppendSignedTenths(StringBuilder sb, int tenths)
    {
        if (tenths >= 0)
        {
            sb.Append('+');
        }
        else
        {
            sb.Append('-');
            tenths = -tenths;
        }

        AppendInt(sb, tenths / 10);
        sb.Append('.');
        AppendInt(sb, tenths % 10);
    }

    private static void AppendHundredths(StringBuilder sb, int hundredths)
    {
        if (hundredths < 0)
        {
            sb.Append('-');
            hundredths = -hundredths;
        }

        AppendInt(sb, hundredths / 100);
        sb.Append('.');
        int rem = hundredths % 100;
        if (rem < 10)
        {
            sb.Append('0');
        }

        AppendInt(sb, rem);
    }
}
