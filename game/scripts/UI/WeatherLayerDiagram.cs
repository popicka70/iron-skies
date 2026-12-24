using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.UI;

/// <summary>
/// Clouds by height over the next hours at the start place: time runs to the right, height upwards.
/// Darker blocks cover more of the sky; blue lines below them are rain or snow.
/// </summary>
public sealed partial class WeatherLayerDiagram : Control
{
    private const int Columns = 48;
    private const double Hours = 4.0;
    private const float TopM = 12_000.0f;
    private const float LeftMargin = 34.0f;
    private const float BottomMargin = 14.0f;

    private readonly List<(int Column, double BaseM, double TopM, double Cover)> _blocks = [];
    private readonly double[] _rain = new double[Columns];
    private readonly double[] _freezing = new double[Columns];

    public WeatherLayerDiagram()
    {
        CustomMinimumSize = new Vector2(0.0f, 104.0f);
        MouseFilter = MouseFilterEnum.Ignore;
    }

    public void Show(WeatherPreset preset, double latDeg, double lonDeg)
    {
        _blocks.Clear();
        for (int i = 0; i < Columns; i++)
        {
            double time = i * Hours * 3_600.0 / Columns;
            WeatherSample sample = preset.SampleAt(latDeg, lonDeg, WeatherPreset.ReferenceHeightM, time);
            _rain[i] = Math.Max(sample.PrecipitationIntensity, 0.4 * sample.ThunderstormActivity);
            _freezing[i] = sample.FreezingLevelMslM;
            IReadOnlyList<CloudLayerSpec> layers = preset.Timeline is { } timeline
                ? timeline.StateAt(timeline.LocalTimeSec(latDeg, lonDeg, time), "preview").CloudLayers
                : [sample.LowCloud, sample.MidCloud, sample.HighCloud];
            foreach (CloudLayerSpec layer in layers)
            {
                if (layer.Coverage > 0.03)
                {
                    _blocks.Add((i, layer.BaseMslM, layer.TopMslM, layer.Coverage));
                }
            }
        }

        QueueRedraw();
    }

    public override void _Draw()
    {
        Font font = GetThemeDefaultFont();
        var area = new Rect2(LeftMargin, 2.0f, Size.X - LeftMargin - 4.0f, Size.Y - BottomMargin - 4.0f);
        if (area.Size.X < 40.0f || area.Size.Y < 20.0f)
        {
            return;
        }

        var text = new Color(0.72f, 0.80f, 0.76f);
        DrawRect(area, new Color(0.16f, 0.27f, 0.38f));
        float width = area.Size.X / Columns;
        float Y(double metres) => area.End.Y - (float)Math.Clamp(metres / TopM, 0.0, 1.0) * area.Size.Y;
        foreach ((int column, double bottom, double top, double cover) in _blocks)
        {
            float high = Y(top), low = Math.Max(Y(bottom), high + 2.0f);
            float grey = 0.95f - 0.35f * (float)cover;
            float left = Mathf.Round(area.Position.X + column * width);  // whole pixels: no seams
            DrawRect(
                new Rect2(left, high, Mathf.Round(area.Position.X + (column + 1) * width) - left, low - high),
                new Color(grey, grey, grey, 0.25f + 0.7f * (float)cover));
        }

        for (int i = 0; i < Columns; i++)
        {
            float x = area.Position.X + (i + 0.5f) * width;
            if (_rain[i] > 0.03)
            {
                DrawLine(
                    new Vector2(x, area.End.Y), new Vector2(x, area.End.Y - 0.14f * area.Size.Y),
                    new Color(0.45f, 0.70f, 1.0f, 0.35f + 0.65f * (float)Math.Min(1.0, _rain[i])), 1.5f);
            }

            if (i > 0)
            {
                DrawLine(new Vector2(x - width, Y(_freezing[i - 1])), new Vector2(x, Y(_freezing[i])), new Color(0.6f, 0.9f, 1.0f, 0.8f), 1.0f);
            }
        }

        for (int km = 0; km <= 12; km += 4)
        {
            DrawString(font, new Vector2(0.0f, Y(km * 1_000.0) + 4.0f), $"{km} km", HorizontalAlignment.Right, LeftMargin - 4.0f, 10, text);
        }

        for (int hour = 0; hour <= (int)Hours; hour++)
        {
            float x = area.Position.X + (float)(hour / Hours) * area.Size.X;
            DrawLine(new Vector2(x, area.Position.Y), new Vector2(x, area.End.Y), new Color(1.0f, 1.0f, 1.0f, 0.12f), 1.0f);
            DrawString(
                font, new Vector2(Math.Min(x - 10.0f, area.End.X - 26.0f), Size.Y - 2.0f),
                string.Create(CultureInfo.InvariantCulture, $"+{hour} h"), HorizontalAlignment.Left, -1.0f, 10, text);
        }
    }
}
