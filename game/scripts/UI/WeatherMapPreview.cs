using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.Game.World;

namespace IronSkies.Game.UI;

/// <summary>
/// Windy.com-inspired interactive multi-layer continental weather map preview for the
/// 4,000 × 4,000 km <c>europe-1944</c> theatre. Displays four switchable meteorological
/// layers (Radar/Rain/Thunder/Snow, Clouds, Wind barbs, Temp/0°C freezing isotherm) with
/// live hover/click <see cref="RegionalWeatherMap.SampleAt"/> inspection.
/// </summary>
public sealed partial class WeatherMapPreview : VBoxContainer
{
    private readonly Button[] _layerButtons = new Button[4];
    private WeatherMapCanvas _canvas = null!;
    private WeatherMapLegendBar _legendBar = null!;
    private Label _readoutLabel = null!;

    private WeatherPreset? _preset;
    private WeatherMapPreviewData? _preview;
    private WeatherMapLayer _activeLayer = WeatherMapLayer.Radar;
    private double _previewTimeSec;

    private bool _hasSpawnPin;
    private double _spawnLatDeg = 49.27;
    private double _spawnLonDeg = -0.36;
    private string _spawnLabel = "Normandy";

    private bool _hasProbe;
    private bool _probePinned;
    private double _probeLatDeg;
    private double _probeLonDeg;
    private WeatherPreviewCell _probeCell;

    public event Action<WeatherMapLayer>? LayerChanged;

    public WeatherMapLayer ActiveLayer => _activeLayer;

    public WeatherMapPreview()
    {
        AddThemeConstantOverride("separation", 4);
        BuildLayout();
    }

    public void SetPreset(WeatherPreset? preset)
    {
        _preset = preset;
        if (!SupportsTimePreview)
        {
            _previewTimeSec = 0.0;
        }

        SyncTimeControls();
        RebuildPreviewAndRedraw();
    }

    private void RebuildPreviewAndRedraw()
    {
        _preview = _preset is null ? null : WeatherMapPreviewModel.BuildPreview(_preset, simTimeSec: _previewTimeSec);
        RefreshProbeSample();
        _canvas.UpdateData(_preset, _preview, _activeLayer, _previewTimeSec);
        _legendBar.SetLayer(_activeLayer);
        RefreshReadout();
    }

    public void SetLayer(WeatherMapLayer layer, bool notify = false)
    {
        bool changed = _activeLayer != layer;
        _activeLayer = layer;
        SyncLayerButtonStyles();
        _canvas.UpdateData(_preset, _preview, _activeLayer, _previewTimeSec);
        _legendBar.SetLayer(_activeLayer);
        RefreshReadout();
        if (notify && changed)
        {
            LayerChanged?.Invoke(layer);
        }
    }

    public void SetSpawnLocation(double latDeg, double lonDeg, string label)
    {
        _hasSpawnPin = true;
        _spawnLatDeg = latDeg;
        _spawnLonDeg = lonDeg;
        _spawnLabel = string.IsNullOrWhiteSpace(label) ? "Spawn" : label;
        _canvas.SetSpawnPin(_hasSpawnPin, _spawnLatDeg, _spawnLonDeg, _spawnLabel);
        RefreshReadout();
    }

    public void SetPinnedProbe(double latDeg, double lonDeg)
    {
        _hasProbe = true;
        _probePinned = true;
        _probeLatDeg = Math.Clamp(latDeg, WeatherMapPreviewModel.MinLatDeg, WeatherMapPreviewModel.MaxLatDeg);
        _probeLonDeg = Math.Clamp(lonDeg, WeatherMapPreviewModel.MinLonDeg, WeatherMapPreviewModel.MaxLonDeg);
        RefreshProbeSample();
        _canvas.SetHoverProbe(_hasProbe, _probeLatDeg, _probeLonDeg, _probeCell, _probePinned);
        RefreshReadout();
    }

    public void ClearPinnedProbe()
    {
        _probePinned = false;
        _hasProbe = false;
        _canvas.SetHoverProbe(false, 0.0, 0.0, default, false);
        RefreshReadout();
    }

    public void ApplyLocalizedTexts()
    {
        _layerButtons[(int)WeatherMapLayer.Radar].Text = LocalizationService.Tr("weather.map.tab.radar");
        _layerButtons[(int)WeatherMapLayer.Clouds].Text = LocalizationService.Tr("weather.map.tab.clouds");
        _layerButtons[(int)WeatherMapLayer.Wind].Text = LocalizationService.Tr("weather.map.tab.wind");
        _layerButtons[(int)WeatherMapLayer.Temperature].Text = LocalizationService.Tr("weather.map.tab.temp");
        LocalizeTimeControls();
        _legendBar.QueueRedraw();
        RefreshReadout();
    }

    private void BuildLayout()
    {
        var tabRow = new HBoxContainer();
        tabRow.AddThemeConstantOverride("separation", 4);
        AddChild(tabRow);

        (WeatherMapLayer Layer, string Key)[] tabs =
        {
            (WeatherMapLayer.Radar, "weather.map.tab.radar"),
            (WeatherMapLayer.Clouds, "weather.map.tab.clouds"),
            (WeatherMapLayer.Wind, "weather.map.tab.wind"),
            (WeatherMapLayer.Temperature, "weather.map.tab.temp"),
        };

        for (int i = 0; i < tabs.Length; i++)
        {
            WeatherMapLayer layer = tabs[i].Layer;
            var btn = new Button
            {
                Text = LocalizationService.Tr(tabs[i].Key),
                ToggleMode = true,
                SizeFlagsHorizontal = SizeFlags.ExpandFill,
                CustomMinimumSize = new Vector2(0.0f, 24.0f),
            };
            btn.AddThemeFontSizeOverride("font_size", 11);
            btn.Pressed += () => SetLayer(layer, notify: true);
            tabRow.AddChild(btn);
            _layerButtons[i] = btn;
        }

        BuildTimeControls();

        _canvas = new WeatherMapCanvas
        {
            CustomMinimumSize = new Vector2(360.0f, 248.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
            SizeFlagsVertical = SizeFlags.ExpandFill,
            ClipContents = true,
            MouseFilter = MouseFilterEnum.Stop,
        };
        _canvas.HoverChanged += OnCanvasHoverChanged;
        _canvas.ProbeClicked += OnCanvasProbeClicked;
        _canvas.HoverExited += OnCanvasHoverExited;
        AddChild(_canvas);

        _legendBar = new WeatherMapLegendBar
        {
            CustomMinimumSize = new Vector2(0.0f, 18.0f),
            SizeFlagsHorizontal = SizeFlags.ExpandFill,
        };
        AddChild(_legendBar);

        _readoutLabel = new Label
        {
            Text = "",
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            CustomMinimumSize = new Vector2(0.0f, 30.0f),
        };
        _readoutLabel.AddThemeFontSizeOverride("font_size", 11);
        _readoutLabel.AddThemeColorOverride("font_color", new Color(0.80f, 0.89f, 0.92f));
        AddChild(_readoutLabel);

        SyncLayerButtonStyles();
    }

    private void SyncLayerButtonStyles()
    {
        for (int i = 0; i < _layerButtons.Length; i++)
        {
            bool active = i == (int)_activeLayer;
            Button btn = _layerButtons[i];
            btn.SetPressedNoSignal(active);

            var style = new StyleBoxFlat
            {
                BgColor = active
                    ? new Color(0.14f, 0.34f, 0.44f, 0.96f)
                    : new Color(0.08f, 0.12f, 0.17f, 0.92f),
                BorderColor = active
                    ? new Color(0.36f, 0.82f, 0.95f, 1.0f)
                    : new Color(0.24f, 0.32f, 0.40f, 0.75f),
                BorderWidthBottom = active ? 2 : 1,
                BorderWidthTop = 1,
                BorderWidthLeft = 1,
                BorderWidthRight = 1,
                CornerRadiusTopLeft = 4,
                CornerRadiusTopRight = 4,
                CornerRadiusBottomLeft = 4,
                CornerRadiusBottomRight = 4,
                ContentMarginLeft = 6,
                ContentMarginRight = 6,
                ContentMarginTop = 2,
                ContentMarginBottom = 2,
            };
            btn.AddThemeStyleboxOverride("normal", style);
            btn.AddThemeStyleboxOverride("pressed", style);
            btn.AddThemeStyleboxOverride("hover", style);
            btn.AddThemeColorOverride("font_color",
                active ? new Color(0.96f, 0.99f, 1.0f) : new Color(0.70f, 0.78f, 0.84f));
            btn.AddThemeColorOverride("font_pressed_color", new Color(0.96f, 0.99f, 1.0f));
        }
    }

    private void OnCanvasHoverChanged(double latDeg, double lonDeg)
    {
        if (_probePinned)
        {
            return;
        }

        _hasProbe = true;
        _probeLatDeg = latDeg;
        _probeLonDeg = lonDeg;
        RefreshProbeSample();
        _canvas.SetHoverProbe(true, latDeg, lonDeg, _probeCell, pinned: false);
        RefreshReadout();
    }

    private void OnCanvasProbeClicked(double latDeg, double lonDeg, bool rightClick)
    {
        if (rightClick)
        {
            ClearPinnedProbe();
            return;
        }

        SetPinnedProbe(latDeg, lonDeg);
    }

    private void OnCanvasHoverExited()
    {
        if (_probePinned)
        {
            return;
        }

        _hasProbe = false;
        _canvas.SetHoverProbe(false, 0.0, 0.0, default, pinned: false);
        RefreshReadout();
    }

    private void RefreshProbeSample()
    {
        if (_preset is null || !_hasProbe)
        {
            return;
        }

        _probeCell = WeatherMapPreviewModel.InspectAt(_preset, _probeLatDeg, _probeLonDeg, _previewTimeSec);
    }

    private void RefreshReadout()
    {
        if (_preset is null)
        {
            _readoutLabel.Text = "";
            return;
        }

        WeatherPreviewCell cell;
        string prefix;
        if (_hasProbe)
        {
            cell = _probeCell;
            prefix = FormatLatLon(cell.LatDeg, cell.LonDeg);
        }
        else if (_hasSpawnPin)
        {
            cell = WeatherMapPreviewModel.InspectAt(_preset, _spawnLatDeg, _spawnLonDeg, _previewTimeSec);
            prefix = $"{_spawnLabel} ({FormatLatLon(_spawnLatDeg, _spawnLonDeg)})";
        }
        else
        {
            cell = WeatherMapPreviewModel.InspectAt(_preset, 49.27, -0.36, _previewTimeSec);
            prefix = FormatLatLon(49.27, -0.36);
        }

        if (_previewTimeSec > 60.0)
        {
            prefix = $"{prefix} [{FormatTimeButtonLabel(_previewTimeSec / 3_600.0)}]";
        }

        double windKt = cell.WindSpeedMs * WeatherMapPreviewModel.KnotsPerMs;
        double windKmh = cell.WindSpeedMs * 3.6;
        string compass = WeatherMapPreviewModel.CompassLabel(cell.WindDirectionDeg);
        string cloudText = cell.TotalCloudCoverage > 0.05
            ? string.Format(
                CultureInfo.InvariantCulture,
                "{0:F0}% @{1:F0}m",
                cell.TotalCloudCoverage * 100.0,
                cell.LowestCloudBaseMslM)
            : LocalizationService.Tr("weather.map.clear");

        string precipText = FormatPrecip(cell);
        _readoutLabel.Text = string.Format(
            CultureInfo.InvariantCulture,
            "{0} · {1:+0.0;-0.0;0.0}°C (0°C @{2:F0}m) · {3} {4:F0}kt ({5:F0}km/h)\n{6} {7} · {8} · Vis {9:0.#}km · {10:F0}hPa",
            prefix,
            cell.TemperatureC,
            cell.FreezingLevelMslM,
            compass,
            windKt,
            windKmh,
            LocalizationService.Tr("weather.map.clouds_short"),
            cloudText,
            precipText,
            cell.VisibilityKm,
            cell.EstimatedPressureHpa);
    }

    internal static string FormatLatLon(double latDeg, double lonDeg)
    {
        string ns = latDeg >= 0.0 ? "N" : "S";
        string ew = lonDeg >= 0.0 ? "E" : "W";
        return string.Format(
            CultureInfo.InvariantCulture,
            "{0:F1}°{1} {2:F1}°{3}",
            Math.Abs(latDeg),
            ns,
            Math.Abs(lonDeg),
            ew);
    }

    internal static string FormatPrecip(in WeatherPreviewCell cell)
    {
        if (cell.PrecipitationIntensity <= 0.02 || cell.PrecipitationKind == PrecipitationKind.None)
        {
            return LocalizationService.Tr("weather.map.dry");
        }

        if (cell.PrecipitationKind == PrecipitationKind.Snow)
        {
            return string.Format(
                CultureInfo.InvariantCulture,
                "{0} {1:0.0}mm/h",
                LocalizationService.Tr("weather.cond.snow"),
                cell.SnowMmPerHour);
        }

        if (cell.ThunderstormActivity >= 0.40)
        {
            return string.Format(
                CultureInfo.InvariantCulture,
                "{0} {1:0.0}mm/h",
                LocalizationService.Tr("weather.map.thunder"),
                cell.RainMmPerHour);
        }

        return string.Format(
            CultureInfo.InvariantCulture,
            "{0} {1:0.0}mm/h",
            LocalizationService.Tr("weather.cond.rain"),
            cell.RainMmPerHour);
    }

    private sealed partial class WeatherMapLegendBar : Control
    {
        private WeatherMapLayer _layer = WeatherMapLayer.Radar;

        public void SetLayer(WeatherMapLayer layer)
        {
            _layer = layer;
            QueueRedraw();
        }

        public override void _Draw()
        {
            Vector2 sz = Size;
            if (sz.X < 40.0f || sz.Y < 10.0f)
            {
                return;
            }

            Font? font = ThemeDB.FallbackFont;
            const int fontSize = 10;
            (Color[] Stops, string[] Labels) = _layer switch
            {
                WeatherMapLayer.Radar => (
                    new[]
                    {
                        new Color(0.08f, 0.14f, 0.22f),
                        new Color(0.14f, 0.72f, 0.48f),
                        new Color(0.96f, 0.84f, 0.14f),
                        new Color(0.95f, 0.26f, 0.16f),
                        new Color(0.90f, 0.20f, 0.80f),
                        new Color(0.55f, 0.88f, 1.0f),
                    },
                    new[] { "Dry", "Light", "Mod", "Heavy", "Storm", "Snow" }
                ),
                WeatherMapLayer.Clouds => (
                    new[]
                    {
                        new Color(0.05f, 0.095f, 0.165f),
                        new Color(0.42f, 0.52f, 0.62f),
                        new Color(0.72f, 0.80f, 0.88f),
                        new Color(0.88f, 0.93f, 0.98f),
                        new Color(0.96f, 0.98f, 1.00f),
                    },
                    new[] { "Clear", "Low", "Mid", "Dense", "Anvil" }
                ),
                WeatherMapLayer.Wind => (
                    new[]
                    {
                        new Color(0.11f, 0.30f, 0.62f),
                        new Color(0.18f, 0.72f, 0.54f),
                        new Color(0.95f, 0.78f, 0.16f),
                        new Color(0.92f, 0.26f, 0.20f),
                        new Color(0.76f, 0.16f, 0.86f),
                    },
                    new[] { "5kt", "15kt", "25kt", "35kt", "50kt+" }
                ),
                _ => (
                    new[]
                    {
                        new Color(0.36f, 0.24f, 0.86f),
                        new Color(0.18f, 0.72f, 0.96f),
                        new Color(0.28f, 0.80f, 0.42f),
                        new Color(0.95f, 0.84f, 0.18f),
                        new Color(0.94f, 0.32f, 0.14f),
                    },
                    new[] { "-15°C", "0°C", "10°C", "20°C", "32°C" }
                ),
            };

            float barH = 6.0f;
            int segs = 40;
            float segW = sz.X / segs;
            for (int i = 0; i < segs; i++)
            {
                float t = (i + 0.5f) / segs;
                float scaled = t * (Stops.Length - 1);
                int idx = Math.Clamp((int)scaled, 0, Stops.Length - 2);
                float frac = scaled - idx;
                Color col = Stops[idx].Lerp(Stops[idx + 1], frac);
                DrawRect(new Rect2(i * segW, 0.0f, segW + 0.6f, barH), col, filled: true);
            }

            if (font is not null)
            {
                for (int i = 0; i < Labels.Length; i++)
                {
                    float u = i / (float)Math.Max(1, Labels.Length - 1);
                    float x = u * sz.X;
                    HorizontalAlignment align = i == 0
                        ? HorizontalAlignment.Left
                        : i == Labels.Length - 1
                            ? HorizontalAlignment.Right
                            : HorizontalAlignment.Center;
                    float width = 52.0f;
                    float drawX = align switch
                    {
                        HorizontalAlignment.Left => 0.0f,
                        HorizontalAlignment.Right => sz.X - width,
                        _ => Math.Clamp(x - width * 0.5f, 0.0f, sz.X - width),
                    };
                    DrawString(
                        font,
                        new Vector2(drawX, barH + 10.0f),
                        Labels[i],
                        align,
                        width,
                        fontSize,
                        new Color(0.72f, 0.80f, 0.86f));
                }
            }
        }
    }

    private sealed partial class WeatherMapCanvas : Control
    {
        public event Action<double, double>? HoverChanged;
        public event Action<double, double, bool>? ProbeClicked;
        public event Action? HoverExited;

        private WeatherPreset? _preset;
        private WeatherMapPreviewData? _preview;
        private WeatherMapLayer _layer = WeatherMapLayer.Radar;
        private double _simTimeSec;
        private ImageTexture? _heatmapTexture;

        private bool _hasSpawnPin;
        private double _spawnLatDeg;
        private double _spawnLonDeg;
        private string _spawnLabel = "";

        private bool _hasProbe;
        private bool _probePinned;
        private double _probeLatDeg;
        private double _probeLonDeg;
        private WeatherPreviewCell _probeCell;

        public WeatherMapCanvas()
        {
            MouseExited += () => HoverExited?.Invoke();
        }

        public void UpdateData(
            WeatherPreset? preset,
            WeatherMapPreviewData? preview,
            WeatherMapLayer layer,
            double simTimeSec = 0.0)
        {
            _preset = preset;
            _preview = preview;
            _layer = layer;
            _simTimeSec = simTimeSec;
            RebuildHeatmapTexture();
            QueueRedraw();
        }

        public void SetSpawnPin(bool visible, double latDeg, double lonDeg, string label)
        {
            _hasSpawnPin = visible;
            _spawnLatDeg = latDeg;
            _spawnLonDeg = lonDeg;
            _spawnLabel = label;
            QueueRedraw();
        }

        public void SetHoverProbe(bool active, double latDeg, double lonDeg, in WeatherPreviewCell cell, bool pinned)
        {
            _hasProbe = active;
            _probeLatDeg = latDeg;
            _probeLonDeg = lonDeg;
            _probeCell = cell;
            _probePinned = pinned;
            QueueRedraw();
        }

        public override void _GuiInput(InputEvent @event)
        {
            Vector2 sz = Size;
            if (sz.X <= 4.0f || sz.Y <= 4.0f)
            {
                return;
            }

            if (@event is InputEventMouseMotion motion)
            {
                double u = Math.Clamp(motion.Position.X / sz.X, 0.0, 1.0);
                double v = Math.Clamp(motion.Position.Y / sz.Y, 0.0, 1.0);
                (double lat, double lon) = WeatherMapPreviewModel.Unproject(u, v);
                HoverChanged?.Invoke(lat, lon);
            }
            else if (@event is InputEventMouseButton mb && mb.Pressed)
            {
                if (mb.ButtonIndex == MouseButton.Left || mb.ButtonIndex == MouseButton.Right)
                {
                    double u = Math.Clamp(mb.Position.X / sz.X, 0.0, 1.0);
                    double v = Math.Clamp(mb.Position.Y / sz.Y, 0.0, 1.0);
                    (double lat, double lon) = WeatherMapPreviewModel.Unproject(u, v);
                    ProbeClicked?.Invoke(lat, lon, mb.ButtonIndex == MouseButton.Right);
                    AcceptEvent();
                }
            }
        }

        private void RebuildHeatmapTexture()
        {
            if (_preview is null)
            {
                _heatmapTexture = null;
                return;
            }

            int w = _preview.Cols;
            int h = _preview.Rows;
            byte[] rgba = new byte[w * h * 4];
            for (int r = 0; r < h; r++)
            {
                for (int c = 0; c < w; c++)
                {
                    WeatherPreviewCell cell = _preview.CellAt(c, r);
                    (double cr, double cg, double cb, double ca) =
                        WeatherMapPreviewModel.EvaluateLayerColor(cell, _layer);
                    int idx = (r * w + c) * 4;
                    rgba[idx] = ToByte(cr);
                    rgba[idx + 1] = ToByte(cg);
                    rgba[idx + 2] = ToByte(cb);
                    rgba[idx + 3] = ToByte(ca);
                }
            }

            Image img = Image.CreateFromData(w, h, useMipmaps: false, Image.Format.Rgba8, rgba);
            _heatmapTexture = ImageTexture.CreateFromImage(img);
        }

        public override void _Draw()
        {
            Vector2 sz = Size;
            if (sz.X < 20.0f || sz.Y < 20.0f)
            {
                return;
            }

            var rect = new Rect2(Vector2.Zero, sz);

            // 1. Deep maritime navy sea + Natural Earth 110 m land fill.
            DrawRect(rect, SeaBaseColor, filled: true);
            DrawLandPolygons(sz);

            // 2. Subtle graticule lines (5°/10° grid).
            DrawGraticule(sz);

            // 3. Smooth bilinear-interpolated meteorological heatmap.
            if (_heatmapTexture is not null)
            {
                DrawTextureRect(_heatmapTexture, rect, tile: false);
            }

            // 4. European & North African coastline contours (skip clip-frame boundary edges).
            DrawCoastlines(sz);

            // 5. Layer-specific vector overlays (lightning, snow stipple, wind barbs, 0°C isotherm, fog).
            if (_preview is not null)
            {
                DrawLayerVectors(sz, _preview);
            }

            // 6. WW2 theatre hub markers.
            DrawHubs(sz);

            // 7. Selected airbase / spawn pin + local wind vector.
            if (_hasSpawnPin)
            {
                DrawSpawnPin(sz);
            }

            // 8. Hover / pinned probe crosshair + floating Windy-style inspector card.
            if (_hasProbe)
            {
                DrawHoverInspector(sz);
            }

            // 9. Crisp bezel border.
            DrawRect(rect, new Color(0.28f, 0.42f, 0.52f, 0.85f), filled: false, width: 1.5f);
        }

        private void DrawGraticule(Vector2 sz)
        {
            var gridColor = new Color(0.22f, 0.34f, 0.46f, 0.28f);
            var labelColor = new Color(0.45f, 0.58f, 0.68f, 0.65f);
            Font? font = ThemeDB.FallbackFont;

            for (double lat = 35.0; lat <= 60.0; lat += 5.0)
            {
                (_, double v) = WeatherMapPreviewModel.Project(lat, 0.0);
                float y = (float)(v * sz.Y);
                DrawLine(new Vector2(0.0f, y), new Vector2(sz.X, y), gridColor, 1.0f);
                if (font is not null && ((int)lat % 10 == 0))
                {
                    DrawString(font, new Vector2(4.0f, y - 2.0f), $"{lat:F0}°N", HorizontalAlignment.Left, -1, 9, labelColor);
                }
            }

            for (double lon = -10.0; lon <= 30.0; lon += 10.0)
            {
                (double u, _) = WeatherMapPreviewModel.Project(45.0, lon);
                float x = (float)(u * sz.X);
                DrawLine(new Vector2(x, 0.0f), new Vector2(x, sz.Y), gridColor, 1.0f);
                if (font is not null && lon > -10.0 && lon < 30.0)
                {
                    string lbl = lon == 0.0 ? "0°" : lon > 0.0 ? $"{lon:F0}°E" : $"{-lon:F0}°W";
                    DrawString(font, new Vector2(x + 2.0f, sz.Y - 4.0f), lbl, HorizontalAlignment.Left, -1, 9, labelColor);
                }
            }
        }

        private void DrawCoastlines(Vector2 sz)
        {
            var casingColor = new Color(0.03f, 0.06f, 0.10f, 0.82f);
            var lineColor = new Color(0.84f, 0.90f, 0.95f, 0.84f);

            WeatherMapPolyline[] lines = EuropeanCoastlinesData.Polygons;
            var run = new System.Collections.Generic.List<Vector2>(128);
            for (int i = 0; i < lines.Length; i++)
            {
                double[] pairs = lines[i].LatLonPairs;
                int count = pairs.Length / 2;
                if (count < 2)
                {
                    continue;
                }

                run.Clear();
                for (int k = 0; k < count; k++)
                {
                    int next = (k + 1) % count;
                    double lat0 = pairs[k * 2];
                    double lon0 = pairs[k * 2 + 1];
                    double lat1 = pairs[next * 2];
                    double lon1 = pairs[next * 2 + 1];
                    if (EuropeanCoastlinesData.IsClipBoundarySegment(lat0, lon0, lat1, lon1))
                    {
                        FlushCoastRun(run, casingColor, lineColor);
                        continue;
                    }

                    (double u0, double v0) = WeatherMapPreviewModel.ProjectUnclamped(lat0, lon0);
                    (double u1, double v1) = WeatherMapPreviewModel.ProjectUnclamped(lat1, lon1);
                    var p0 = new Vector2((float)(u0 * sz.X), (float)(v0 * sz.Y));
                    var p1 = new Vector2((float)(u1 * sz.X), (float)(v1 * sz.Y));
                    if (run.Count == 0)
                    {
                        run.Add(p0);
                    }

                    run.Add(p1);
                }

                FlushCoastRun(run, casingColor, lineColor);
            }
        }

        private void FlushCoastRun(System.Collections.Generic.List<Vector2> run, Color casing, Color line)
        {
            if (run.Count >= 2)
            {
                Vector2[] pts = run.ToArray();
                DrawPolyline(pts, casing, 2.5f, antialiased: true);
                DrawPolyline(pts, line, 1.25f, antialiased: true);
            }

            run.Clear();
        }

        private void DrawLayerVectors(Vector2 sz, WeatherMapPreviewData preview)
        {
            Font? font = ThemeDB.FallbackFont;

            if (_layer == WeatherMapLayer.Radar)
            {
                DrawIsobars(sz, preview, alphaScale: 0.78f);
                DrawSynopticFronts(sz, preview, alphaScale: 0.95f);

                // Draw snow stipple dots and lightning bolt icons on coarser stride for 104x72 grid.
                for (int r = 2; r < preview.Rows - 2; r += 4)
                {
                    for (int c = 2; c < preview.Cols - 2; c += 4)
                    {
                        WeatherPreviewCell cell = preview.CellAt(c, r);
                        float x = (c + 0.5f) / preview.Cols * sz.X;
                        float y = (r + 0.5f) / preview.Rows * sz.Y;

                        if (cell.PrecipitationKind == PrecipitationKind.Snow && cell.PrecipitationIntensity >= 0.30)
                        {
                            DrawCircle(new Vector2(x, y), 1.6f, new Color(0.92f, 0.98f, 1.0f, 0.85f));
                        }
                        else if (cell.ThunderstormActivity >= 0.42 && (((r + c) / 4) % 3 == 0))
                        {
                            DrawLightningBolt(new Vector2(x, y), 6.5f);
                        }
                    }
                }

                DrawSynopticBadges(sz, preview, font, showPressure: true);
            }
            else if (_layer == WeatherMapLayer.Wind)
            {
                DrawIsobars(sz, preview, alphaScale: 0.70f);
                DrawWindStreamlines(sz, preview, alphaScale: 0.92f);
                DrawSynopticFronts(sz, preview, alphaScale: 0.72f);

                // Authentic WMO wind barbs on a clean 7x5 subsample of the 11x7 lattice.
                int wCols = WeatherMapPreviewModel.DefaultWindCols;
                int wRows = WeatherMapPreviewModel.DefaultWindRows;
                for (int wr = 0; wr < wRows; wr++)
                {
                    if ((wr & 1) == 1 && wr != wRows / 2) continue;
                    for (int wc = 0; wc < wCols; wc++)
                    {
                        if ((wc & 1) == 1 && wc != 1 && wc != wCols - 2) continue;
                        int idx = wr * wCols + wc;
                        if (idx >= preview.WindPoints.Length) continue;
                        WeatherPreviewWindPoint wp = preview.WindPoints[idx];
                        Vector2 center = new((float)(wp.U * sz.X), (float)(wp.V * sz.Y));
                        DrawWindBarb(center, wp.DirectionDeg, wp.SpeedKnots);
                    }
                }

                DrawSynopticBadges(sz, preview, font, showPressure: true);
            }
            else if (_layer == WeatherMapLayer.Temperature)
            {
                DrawIsobars(sz, preview, alphaScale: 0.28f);
                DrawSynopticFronts(sz, preview, alphaScale: 0.42f);
                // Draw smooth marching-squares 0 °C freezing isotherm contour + fog hatch ticks.
                var freezeShadow = new Color(0.02f, 0.06f, 0.12f, 0.85f);
                var freezeColor = new Color(0.62f, 0.97f, 1.0f, 0.96f);
                var fogColor = new Color(0.96f, 0.96f, 0.88f, 0.58f);
                float cellW = sz.X / preview.Cols;
                float cellH = sz.Y / preview.Rows;

                for (int r = 0; r < preview.Rows; r += 2)
                {
                    for (int c = 0; c < preview.Cols; c += 2)
                    {
                        WeatherPreviewCell cell = preview.CellAt(c, r);
                        if (cell.VisibilityKm < 4.5 && (((r + c) / 2) % 2 == 0))
                        {
                            float cx = (c + 0.5f) * cellW;
                            float cy = (r + 0.5f) * cellH;
                            DrawLine(
                                new Vector2(cx - 2.5f, cy + 2.0f),
                                new Vector2(cx + 2.5f, cy - 2.0f),
                                fogColor,
                                1.2f);
                        }
                    }
                }

                // Marching squares across dual grid cells (centers of 2x2 neighboring cells).
                Span<Vector2> crossings = stackalloc Vector2[4];
                for (int r = 0; r < preview.Rows - 1; r++)
                {
                    float y0 = (r + 0.5f) * cellH;
                    float y1 = (r + 1.5f) * cellH;
                    for (int c = 0; c < preview.Cols - 1; c++)
                    {
                        float x0 = (c + 0.5f) * cellW;
                        float x1 = (c + 1.5f) * cellW;

                        double tl = preview.CellAt(c, r).TemperatureC;
                        double tr = preview.CellAt(c + 1, r).TemperatureC;
                        double br = preview.CellAt(c + 1, r + 1).TemperatureC;
                        double bl = preview.CellAt(c, r + 1).TemperatureC;

                        int count = 0;
                        if ((tl <= 0.0) != (tr <= 0.0))
                        {
                            float t = (float)(-tl / (tr - tl));
                            crossings[count++] = new Vector2(x0 + t * (x1 - x0), y0);
                        }

                        if ((tr <= 0.0) != (br <= 0.0))
                        {
                            float t = (float)(-tr / (br - tr));
                            crossings[count++] = new Vector2(x1, y0 + t * (y1 - y0));
                        }

                        if ((bl <= 0.0) != (br <= 0.0))
                        {
                            float t = (float)(-bl / (br - bl));
                            crossings[count++] = new Vector2(x0 + t * (x1 - x0), y1);
                        }

                        if ((tl <= 0.0) != (bl <= 0.0))
                        {
                            float t = (float)(-tl / (bl - tl));
                            crossings[count++] = new Vector2(x0, y0 + t * (y1 - y0));
                        }

                        if (count == 2)
                        {
                            DrawLine(crossings[0], crossings[1], freezeShadow, 3.2f, antialiased: true);
                            DrawLine(crossings[0], crossings[1], freezeColor, 1.8f, antialiased: true);
                        }
                        else if (count == 4)
                        {
                            DrawLine(crossings[0], crossings[1], freezeShadow, 3.2f, antialiased: true);
                            DrawLine(crossings[0], crossings[1], freezeColor, 1.8f, antialiased: true);
                            DrawLine(crossings[2], crossings[3], freezeShadow, 3.2f, antialiased: true);
                            DrawLine(crossings[2], crossings[3], freezeColor, 1.8f, antialiased: true);
                        }
                    }
                }

                // Draw crisp °C readouts next to primary European hubs.
                if (font is not null && _preset is not null)
                {
                    WeatherMapHub[] hubs = WeatherMapPreviewModel.EuropeanHubs;
                    for (int i = 0; i < hubs.Length; i++)
                    {
                        if (!hubs[i].IsPrimary)
                        {
                            continue;
                        }

                        WeatherPreviewCell hc = WeatherMapPreviewModel.InspectAt(_preset, hubs[i].LatDeg, hubs[i].LonDeg, _simTimeSec);
                        (double u, double v) = WeatherMapPreviewModel.Project(hubs[i].LatDeg, hubs[i].LonDeg);
                        Vector2 p = new((float)(u * sz.X), (float)(v * sz.Y));
                        string txt = string.Format(CultureInfo.InvariantCulture, "{0:F0}°", hc.TemperatureC);
                        DrawOutlinedText(font, p + new Vector2(5.0f, -4.0f), txt, 10, new Color(1.0f, 0.98f, 0.86f));
                    }
                }
            }
            else if (_layer == WeatherMapLayer.Clouds)
            {
                DrawWindStreamlines(sz, preview, alphaScale: 0.28f);
                DrawIsobars(sz, preview, alphaScale: 0.88f);
                DrawSynopticFronts(sz, preview, alphaScale: 0.96f);
                DrawSynopticBadges(sz, preview, font, showPressure: true);
            }
        }

        private void DrawSynopticBadges(Vector2 sz, WeatherMapPreviewData preview, Font? font, bool showPressure)
        {
            if (font is null)
            {
                return;
            }

            for (int i = 0; i < preview.SynopticMarkers.Length; i++)
            {
                WeatherPreviewSynopticMarker m = preview.SynopticMarkers[i];
                Vector2 pos = new((float)(m.U * sz.X), (float)(m.V * sz.Y));
                Color fill = m.IsLow
                    ? new Color(0.86f, 0.22f, 0.20f, 0.92f)
                    : new Color(0.18f, 0.52f, 0.88f, 0.92f);
                DrawCircle(pos, 9.5f, new Color(0.02f, 0.04f, 0.07f, 0.86f));
                DrawCircle(pos, 8.2f, fill);
                DrawString(
                    font,
                    pos + new Vector2(-8.0f, 4.2f),
                    m.Label,
                    HorizontalAlignment.Center,
                    16.0f,
                    12,
                    Colors.White);

                if (showPressure)
                {
                    string hpa = string.Format(CultureInfo.InvariantCulture, "{0:F0}", m.EstimatedPressureHpa);
                    DrawRect(new Rect2(pos.X - 14.0f, pos.Y + 9.5f, 28.0f, 11.5f), new Color(0.03f, 0.06f, 0.11f, 0.78f), filled: true);
                    DrawString(font, pos + new Vector2(-14.0f, 18.5f), hpa, HorizontalAlignment.Center, 28.0f, 9, new Color(0.95f, 0.98f, 1.0f));
                }

                if (m.HasLightning && _layer == WeatherMapLayer.Radar)
                {
                    DrawLightningBolt(pos + new Vector2(12.0f, -6.0f), 7.5f);
                }
            }
        }

        private void DrawLightningBolt(Vector2 center, float size)
        {
            float s = size * 0.5f;
            Vector2[] bolt =
            {
                center + new Vector2(s * 0.2f, -s * 1.15f),
                center + new Vector2(-s * 0.55f, s * 0.05f),
                center + new Vector2(s * 0.08f, s * 0.05f),
                center + new Vector2(-s * 0.25f, s * 1.15f),
            };
            DrawPolyline(bolt, new Color(0.08f, 0.05f, 0.0f, 0.90f), 3.0f, antialiased: true);
            DrawPolyline(bolt, new Color(1.0f, 0.93f, 0.22f, 1.0f), 1.6f, antialiased: true);
        }

        private void DrawWindArrow(Vector2 center, double fromDeg, double speedKnots)
        {
            if (speedKnots < 1.5)
            {
                DrawArc(center, 2.5f, 0.0f, Mathf.Tau, 10, new Color(0.85f, 0.93f, 1.0f, 0.65f), 1.1f);
                return;
            }

            // Meteorological direction is FROM; air flows TOWARD (fromDeg + 180).
            double towardRad = (fromDeg + 180.0) * Math.PI / 180.0;
            // Screen X = +sin, Screen Y = -cos (North is up = -Y).
            Vector2 dir = new((float)Math.Sin(towardRad), -(float)Math.Cos(towardRad));
            Vector2 perp = new(-dir.Y, dir.X);

            float len = Math.Clamp(7.0f + (float)speedKnots * 0.28f, 8.0f, 18.0f);
            Vector2 tail = center - dir * (len * 0.5f);
            Vector2 tip = center + dir * (len * 0.5f);

            Color arrowColor = speedKnots >= 35.0
                ? new Color(1.0f, 0.88f, 0.96f, 0.96f)
                : new Color(0.95f, 0.98f, 1.0f, 0.88f);

            DrawLine(tail, tip, new Color(0.02f, 0.05f, 0.09f, 0.72f), 2.8f, antialiased: true);
            DrawLine(tail, tip, arrowColor, 1.4f, antialiased: true);

            Vector2 headLeft = tip - dir * 4.2f + perp * 2.8f;
            Vector2 headRight = tip - dir * 4.2f - perp * 2.8f;
            DrawLine(tip, headLeft, arrowColor, 1.4f, antialiased: true);
            DrawLine(tip, headRight, arrowColor, 1.4f, antialiased: true);

            // Add speed fletch tick near tail for gale-force winds (> 22 kt).
            if (speedKnots >= 22.0)
            {
                Vector2 barbBase = tail + dir * 2.5f;
                DrawLine(barbBase, barbBase + perp * 4.2f, arrowColor, 1.3f, antialiased: true);
            }
        }

        private void DrawHubs(Vector2 sz)
        {
            Font? font = ThemeDB.FallbackFont;
            if (font is null)
            {
                return;
            }

            WeatherMapHub[] hubs = WeatherMapPreviewModel.EuropeanHubs;
            for (int i = 0; i < hubs.Length; i++)
            {
                WeatherMapHub h = hubs[i];
                if (!h.IsPrimary)
                {
                    continue;
                }

                (double u, double v) = WeatherMapPreviewModel.Project(h.LatDeg, h.LonDeg);
                Vector2 pos = new((float)(u * sz.X), (float)(v * sz.Y));
                DrawCircle(pos, 2.6f, new Color(0.02f, 0.04f, 0.08f, 0.85f));
                DrawCircle(pos, 1.7f, new Color(0.88f, 0.94f, 0.98f, 0.90f));

                if (_layer != WeatherMapLayer.Temperature)
                {
                    DrawOutlinedText(font, pos + new Vector2(4.0f, 3.0f), h.Name, 9, new Color(0.86f, 0.92f, 0.96f, 0.88f));
                }
            }
        }

        private void DrawSpawnPin(Vector2 sz)
        {
            (double u, double v) = WeatherMapPreviewModel.Project(_spawnLatDeg, _spawnLonDeg);
            Vector2 pos = new((float)(u * sz.X), (float)(v * sz.Y));

            var gold = new Color(1.0f, 0.84f, 0.24f, 1.0f);
            DrawArc(pos, 7.5f, 0.0f, Mathf.Tau, 18, new Color(0.05f, 0.05f, 0.02f, 0.85f), 2.8f);
            DrawArc(pos, 7.5f, 0.0f, Mathf.Tau, 18, gold, 1.6f);
            DrawCircle(pos, 3.0f, gold);

            if (_preset is not null)
            {
                WeatherPreviewCell sc = WeatherMapPreviewModel.InspectAt(_preset, _spawnLatDeg, _spawnLonDeg, _simTimeSec);
                if (sc.WindSpeedMs > 1.0)
                {
                    double towardRad = (sc.WindDirectionDeg + 180.0) * Math.PI / 180.0;
                    Vector2 dir = new((float)Math.Sin(towardRad), -(float)Math.Cos(towardRad));
                    DrawLine(pos, pos + dir * 14.0f, gold, 1.8f, antialiased: true);
                }
            }
        }

        private void DrawHoverInspector(Vector2 sz)
        {
            Font? font = ThemeDB.FallbackFont;
            (double u, double v) = WeatherMapPreviewModel.Project(_probeLatDeg, _probeLonDeg);
            Vector2 pos = new((float)(u * sz.X), (float)(v * sz.Y));

            Color cursorCol = _probePinned
                ? new Color(0.38f, 0.92f, 1.0f, 1.0f)
                : new Color(1.0f, 1.0f, 1.0f, 0.92f);

            // Crisp crosshair at inspected point.
            DrawLine(pos + new Vector2(-8.0f, 0.0f), pos + new Vector2(-3.0f, 0.0f), cursorCol, 1.6f);
            DrawLine(pos + new Vector2(3.0f, 0.0f), pos + new Vector2(8.0f, 0.0f), cursorCol, 1.6f);
            DrawLine(pos + new Vector2(0.0f, -8.0f), pos + new Vector2(0.0f, -3.0f), cursorCol, 1.6f);
            DrawLine(pos + new Vector2(0.0f, 3.0f), pos + new Vector2(0.0f, 8.0f), cursorCol, 1.6f);
            DrawCircle(pos, 2.2f, cursorCol);

            if (font is null)
            {
                return;
            }

            double windKt = _probeCell.WindSpeedMs * WeatherMapPreviewModel.KnotsPerMs;
            string compass = WeatherMapPreviewModel.CompassLabel(_probeCell.WindDirectionDeg);
            string line1 = string.Format(
                CultureInfo.InvariantCulture,
                "{0}  ·  {1:+0.0;-0.0;0.0}°C  ·  {2:F0} hPa",
                FormatLatLon(_probeCell.LatDeg, _probeCell.LonDeg),
                _probeCell.TemperatureC,
                _probeCell.EstimatedPressureHpa);
            string line2 = string.Format(
                CultureInfo.InvariantCulture,
                "Wind {0} {1:F0} kt  ·  Clouds {2:F0}%",
                compass,
                windKt,
                _probeCell.TotalCloudCoverage * 100.0);
            string line3 = string.Format(
                CultureInfo.InvariantCulture,
                "{0}  ·  Vis {1:0.#} km  ·  0°C {2:F0}m",
                FormatPrecip(_probeCell),
                _probeCell.VisibilityKm,
                _probeCell.FreezingLevelMslM);

            float cardW = 236.0f;
            float cardH = 52.0f;
            float cardX = pos.X + 12.0f + cardW <= sz.X - 4.0f
                ? pos.X + 12.0f
                : Math.Max(4.0f, pos.X - cardW - 12.0f);
            float cardY = pos.Y - cardH * 0.5f;
            cardY = Math.Clamp(cardY, 4.0f, Math.Max(4.0f, sz.Y - cardH - 4.0f));

            var cardRect = new Rect2(cardX, cardY, cardW, cardH);
            DrawRect(cardRect, new Color(0.04f, 0.08f, 0.13f, 0.90f), filled: true);
            DrawRect(cardRect, cursorCol with { A = 0.85f }, filled: false, width: 1.2f);

            DrawString(font, new Vector2(cardX + 7.0f, cardY + 14.0f), line1, HorizontalAlignment.Left, cardW - 12.0f, 10, new Color(0.96f, 0.99f, 1.0f));
            DrawString(font, new Vector2(cardX + 7.0f, cardY + 29.0f), line2, HorizontalAlignment.Left, cardW - 12.0f, 10, new Color(0.76f, 0.92f, 0.98f));
            DrawString(font, new Vector2(cardX + 7.0f, cardY + 44.0f), line3, HorizontalAlignment.Left, cardW - 12.0f, 10, new Color(0.84f, 0.90f, 0.78f));
        }

        private void DrawOutlinedText(Font font, Vector2 pos, string text, int fontSize, Color color)
        {
            var shadow = new Color(0.02f, 0.04f, 0.08f, 0.90f);
            DrawString(font, pos + new Vector2(1.0f, 1.0f), text, HorizontalAlignment.Left, -1, fontSize, shadow);
            DrawString(font, pos, text, HorizontalAlignment.Left, -1, fontSize, color);
        }

        private static byte ToByte(double v)
        {
            double clamped = Math.Clamp(v, 0.0, 1.0);
            return (byte)Math.Round(clamped * 255.0);
        }
    }
}
