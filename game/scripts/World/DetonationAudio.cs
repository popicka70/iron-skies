using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Godot <see cref="AudioStreamPlayer"/> driving <see cref="DetonationAudioSynth"/> with
/// physical <c>d / 343 m/s</c> arrival delay. Silent with zero CPU/buffer pushes in
/// headless mode and when no blast voices are pending/active (spec 0057).
/// </summary>
public sealed partial class DetonationAudio : AudioStreamPlayer
{
    private readonly DetonationAudioSynth _synth = new();
    private AudioStreamGeneratorPlayback? _playback;
    private Vector2[]? _buffer;
    private bool _headlessSilent;
    private bool _built;

    private Vector3 _listenerPos;
    private Vector3 _listenerRight = Vector3.Right;

    public void Build()
    {
        if (_built) return;
        _built = true;
        Bus = AudioServer.GetBusIndex("Weapons") >= 0 ? "Weapons" : "Master";
        VolumeDb = 0.0f;

        if (string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            _headlessSilent = true;
            SetProcess(false);
            return;
        }

        _buffer = new Vector2[6144];
        Stream = new AudioStreamGenerator
        {
            MixRate = DetonationAudioSynth.Rate,
            BufferLength = 0.12f,
        };
    }

    public void UpdateListener(Vector3 cameraPos, Vector3 cameraRight, bool cockpitView, double canopyOpenFraction)
    {
        _listenerPos = cameraPos;
        _listenerRight = cameraRight;
        _synth.SetListenerContext(cockpitView, canopyOpenFraction);
    }

    public void ResetAll()
    {
        _synth.Clear();
        if (Playing)
        {
            Stop();
            _playback = null;
        }
    }

    public void Trigger(in DetonationEvent evt, in DetonationFxProfile profile, Vector3 blastPos)
    {
        if (!_built || _headlessSilent) return;

        Vector3 rel = blastPos - _listenerPos;
        double delay = _synth.Trigger(
            in evt,
            in profile,
            new Vec3(rel.X, rel.Y, rel.Z),
            new Vec3(_listenerRight.X, _listenerRight.Y, _listenerRight.Z));
        if (delay >= 0.0 && !Playing)
        {
            Play();
            _playback = GetStreamPlayback() as AudioStreamGeneratorPlayback;
        }
    }

    public override void _Process(double delta)
    {
        if (_headlessSilent || _playback is null || _buffer is null) return;

        if (!_synth.IsActive)
        {
            if (Playing)
            {
                Stop();
                _playback = null;
            }
            return;
        }

        int avail = Math.Min(_playback.GetFramesAvailable(), _buffer.Length);
        if (avail <= 0) return;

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
