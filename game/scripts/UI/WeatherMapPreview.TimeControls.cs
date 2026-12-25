using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.Game.World;

namespace IronSkies.Game.UI;

public sealed partial class WeatherMapPreview
{
    private static readonly double[] ForecastOffsetsHours = [0.0, 2.0, 4.0];
    private readonly Button[] _timeButtons = new Button[3];
    private HBoxContainer _timeRow = null!;
    private Label _timeLabel = null!;

    public double PreviewTimeHours => _previewTimeSec / 3_600.0;

    private bool SupportsTimePreview =>
        _preset is not null && (_preset.Timeline is not null || _preset.Dynamics.IsActive);

    public void SetPreviewTimeHours(double hours)
    {
        double clampedHours = SupportsTimePreview && double.IsFinite(hours)
            ? Math.Clamp(hours, 0.0, 12.0)
            : 0.0;
        _previewTimeSec = clampedHours * 3_600.0;
        SyncTimeControls();
        RebuildPreviewAndRedraw();
    }

    private void BuildTimeControls()
    {
        _timeRow = new HBoxContainer();
        _timeRow.AddThemeConstantOverride("separation", 4);
        AddChild(_timeRow);

        _timeLabel = new Label
        {
            Text = LocalizationService.Tr("weather.map.forecast"),
            VerticalAlignment = VerticalAlignment.Center,
        };
        _timeLabel.AddThemeFontSizeOverride("font_size", 11);
        _timeLabel.AddThemeColorOverride("font_color", new Color(0.68f, 0.78f, 0.84f));
        _timeRow.AddChild(_timeLabel);

        for (int i = 0; i < ForecastOffsetsHours.Length; i++)
        {
            double offsetH = ForecastOffsetsHours[i];
            var btn = new Button
            {
                Text = FormatTimeButtonLabel(offsetH),
                ToggleMode = true,
                CustomMinimumSize = new Vector2(46.0f, 20.0f),
            };
            btn.AddThemeFontSizeOverride("font_size", 10);
            btn.Pressed += () => SetPreviewTimeHours(offsetH);
            _timeRow.AddChild(btn);
            _timeButtons[i] = btn;
        }

        SyncTimeControls();
    }

    private void LocalizeTimeControls()
    {
        if (_timeLabel is null)
        {
            return;
        }

        _timeLabel.Text = LocalizationService.Tr("weather.map.forecast");
        for (int i = 0; i < _timeButtons.Length; i++)
        {
            _timeButtons[i].Text = FormatTimeButtonLabel(ForecastOffsetsHours[i]);
        }
    }

    private void SyncTimeControls()
    {
        if (_timeRow is null)
        {
            return;
        }

        bool canStep = SupportsTimePreview;
        _timeRow.Modulate = canStep ? Colors.White : new Color(1.0f, 1.0f, 1.0f, 0.42f);
        double activeH = _previewTimeSec / 3_600.0;

        for (int i = 0; i < _timeButtons.Length; i++)
        {
            bool active = Math.Abs(activeH - ForecastOffsetsHours[i]) < 0.05;
            Button btn = _timeButtons[i];
            btn.Disabled = !canStep && i > 0;
            btn.SetPressedNoSignal(active);

            var style = new StyleBoxFlat
            {
                BgColor = active
                    ? new Color(0.14f, 0.34f, 0.44f, 0.96f)
                    : new Color(0.08f, 0.12f, 0.17f, 0.90f),
                BorderColor = active
                    ? new Color(0.36f, 0.82f, 0.95f, 1.0f)
                    : new Color(0.24f, 0.32f, 0.40f, 0.72f),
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
                ContentMarginTop = 1,
                ContentMarginBottom = 1,
            };
            btn.AddThemeStyleboxOverride("normal", style);
            btn.AddThemeStyleboxOverride("pressed", style);
            btn.AddThemeStyleboxOverride("hover", style);
            btn.AddThemeStyleboxOverride("disabled", style);
            btn.AddThemeColorOverride("font_color",
                active ? new Color(0.96f, 0.99f, 1.0f) : new Color(0.70f, 0.78f, 0.84f));
            btn.AddThemeColorOverride("font_pressed_color", new Color(0.96f, 0.99f, 1.0f));
        }
    }

    private static string FormatTimeButtonLabel(double offsetHours) =>
        offsetHours <= 0.01
            ? LocalizationService.Tr("weather.map.time_now")
            : LocalizationService.Tr("weather.map.time_offset", offsetHours.ToString("0", CultureInfo.InvariantCulture));
}
