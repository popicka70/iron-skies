using System;
using Godot;

namespace IronSkies.Game.World;

/// <summary>
/// Godot audio player driving <see cref="WeatherAudioSynth"/> onto the <c>Ambience</c>
/// bus. Remains silent with zero CPU/buffer pushes in headless mode and when clear
/// (<c>!IsActive</c>).
/// </summary>
public sealed partial class PrecipitationAudio : AudioStreamPlayer
{
    private readonly WeatherAudioSynth _synth = new();
    private AudioStreamGeneratorPlayback? _playback;
    private Vector2[]? _buffer;
    private bool _headlessSilent;
    private bool _built;

    public void Build()
    {
        if (_built)
        {
            return;
        }

        _built = true;
        Bus = AudioServer.GetBusIndex("Ambience") >= 0 ? "Ambience" : "Master";
        VolumeDb = 0.0f;

        bool headless = string.Equals(
            DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase);
        if (headless)
        {
            _headlessSilent = true;
            SetProcess(false);
            return;
        }

        _buffer = new Vector2[2048];
        Stream = new AudioStreamGenerator
        {
            MixRate = WeatherAudioSynth.Rate,
            BufferLength = 0.12f,
        };
    }

    public void UpdateFrom(
        in IronSkies.FlightModel.Atmosphere.WeatherVisualParams visual,
        bool cockpitView,
        double canopyOpenFraction,
        double delta,
        double thunderDistanceM,
        double airspeedMs)
    {
        if (!_built || _headlessSilent)
        {
            return;
        }

        if (thunderDistanceM > 0.0)
        {
            _synth.Thunder(thunderDistanceM);
        }

        _synth.SetState(in visual, cockpitView, canopyOpenFraction, delta, airspeedMs);
        if (!_synth.IsActive)
        {
            if (Playing)
            {
                Stop();
                _playback = null;
            }
            return;
        }

        if (!Playing)
        {
            Play();
            _playback = GetStreamPlayback() as AudioStreamGeneratorPlayback;
        }
    }

    public override void _Process(double delta)
    {
        if (_headlessSilent || _playback is null || _buffer is null || !_synth.IsActive)
        {
            return;
        }

        int avail = Math.Min(_playback.GetFramesAvailable(), _buffer.Length);
        if (avail <= 0)
        {
            return;
        }

        for (int i = 0; i < avail; i++)
        {
            _synth.Next(out float l, out float r);
            _buffer[i] = new Vector2(l, r);
        }

        _playback.PushBuffer(_buffer.AsSpan(0, avail));
    }

    public override void _ExitTree()
    {
        Stop();
        _playback = null;
    }
}
