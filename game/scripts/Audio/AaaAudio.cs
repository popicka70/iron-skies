using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Audio;

/// <summary>
/// Godot <see cref="AudioStreamPlayer"/> hosting <see cref="AaaAudioSynth"/> on the
/// <c>"Weapons"</c> bus with zero per-frame allocations and zero CPU/buffer pushes in headless
/// mode or when no AAA voices are active (Spec 0164 / ADR-0069).
/// </summary>
public sealed partial class AaaAudio : AudioStreamPlayer
{
    private readonly AaaAudioSynth _synth = new();
    private AudioStreamGeneratorPlayback? _playback;
    private Vector2[]? _buffer;
    private bool _headlessSilent;
    private bool _built;

    private Vector3 _listenerPos;
    private Vector3 _listenerRight = Vector3.Right;
    private double _lastLightAudioTimeSec = -10.0;
    private double _simClockSec;
    private double _idleTailRemainingSec;
    private const double IdleTailSec = 2.5;

    internal GlobeRender? Globe { get; set; }
    private RenderOrigin? _origin;

    public void SetRenderOrigin(RenderOrigin? origin) => _origin = origin;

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

        _buffer = new Vector2[4096];
        Stream = new AudioStreamGenerator
        {
            MixRate = AaaAudioSynth.Rate,
            BufferLength = 0.10f,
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
        _lastLightAudioTimeSec = -10.0;
        if (Playing)
        {
            Stop();
            _playback = null;
        }
    }

    public void TriggerAirburstEnu(Vec3 burstPosEnu, byte caliberCode, bool isSelfDestruct)
    {
        if (!_built || _headlessSilent) return;
        Vector3 worldPos = EnuToGodot(burstPosEnu);
        Vector3 rel = worldPos - _listenerPos;
        double delay = _synth.TriggerAirburst(
            new Vec3(rel.X, rel.Y, rel.Z),
            new Vec3(_listenerRight.X, _listenerRight.Y, _listenerRight.Z),
            AaaFireRecord.DecodeCaliberMm(caliberCode),
            isSelfDestruct);
        EnsurePlaying(delay >= 0.0);
    }

    public void TriggerHeavyMuzzleEnu(Vec3 muzzlePosEnu, byte caliberCode)
    {
        if (!_built || _headlessSilent) return;
        Vector3 worldPos = EnuToGodot(muzzlePosEnu);
        Vector3 rel = worldPos - _listenerPos;
        double delay = _synth.TriggerGroundHeavyMuzzle(
            new Vec3(rel.X, rel.Y, rel.Z),
            new Vec3(_listenerRight.X, _listenerRight.Y, _listenerRight.Z),
            AaaFireRecord.DecodeCaliberMm(caliberCode));
        EnsurePlaying(delay >= 0.0);
    }

    public void TriggerLightFireEnu(Vec3 muzzlePosEnu, byte caliberCode)
    {
        if (!_built || _headlessSilent) return;
        // Soft cadence gate (<= 22 triggers/s) prevents dense quad mounts from starving heavy burst voices.
        if (_simClockSec - _lastLightAudioTimeSec < 0.045)
        {
            return;
        }
        _lastLightAudioTimeSec = _simClockSec;

        Vector3 worldPos = EnuToGodot(muzzlePosEnu);
        Vector3 rel = worldPos - _listenerPos;
        double delay = _synth.TriggerLightGunFire(
            new Vec3(rel.X, rel.Y, rel.Z),
            new Vec3(_listenerRight.X, _listenerRight.Y, _listenerRight.Z),
            AaaFireRecord.DecodeCaliberMm(caliberCode));
        EnsurePlaying(delay >= 0.0);
    }

    public void TriggerShrapnelHit(double normalizedDamage, Vec3 blastPosEnu)
    {
        if (!_built || _headlessSilent) return;
        Vector3 rel = EnuToGodot(blastPosEnu) - _listenerPos;
        double dist = rel.Length();
        double pan = dist > 0.1 ? Math.Clamp(rel.Dot(_listenerRight) / dist, -1.0, 1.0) : 0.0;
        int fragCount = Math.Clamp((int)Math.Ceiling(normalizedDamage * 14.0), 1, 5);
        _synth.TriggerShrapnelPing(fragCount, normalizedDamage, pan);
        EnsurePlaying(true);
    }

    public override void _Process(double delta)
    {
        double dt = Math.Clamp(delta, 0.0, 0.1);
        _simClockSec += dt;
        if (_headlessSilent || _playback is null || _buffer is null) return;

        if (!_synth.IsActive)
        {
            if (_idleTailRemainingSec > 0.0)
            {
                _idleTailRemainingSec -= dt;
                int silenceAvail = Math.Min(_playback.GetFramesAvailable(), _buffer.Length);
                if (silenceAvail > 0)
                {
                    Array.Clear(_buffer, 0, silenceAvail);
                    _playback.PushBuffer(_buffer.AsSpan(0, silenceAvail));
                }
                return;
            }
            if (Playing)
            {
                Stop();
                _playback = null;
            }
            return;
        }

        _idleTailRemainingSec = IdleTailSec;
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

    private void EnsurePlaying(bool triggered)
    {
        if (!triggered) return;
        _idleTailRemainingSec = IdleTailSec;
        if (!Playing)
        {
            Play();
            _playback = GetStreamPlayback() as AudioStreamGeneratorPlayback;
        }
    }

    private Vector3 EnuToGodot(Vec3 enu)
    {
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        if (Globe is { } globe)
        {
            GlobeGeodesy.Frame anchor = globe.UnitAt(originE, originN).Basis;
            GlobeGeodesy.Frame surf = globe.SurfaceAt(enu.X, enu.Y);
            return SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * enu.Z));
        }

        return new Vector3((float)(enu.X - originE), (float)enu.Z, (float)-(enu.Y - originN));
    }
}
