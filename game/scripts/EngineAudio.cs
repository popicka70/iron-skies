using System;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Aircraft;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

/// <summary>
/// Player audio generator. Uses authored engine voices when available and retains the old
/// generic firing/propeller oscillator for aircraft without audio data.
/// </summary>
public sealed partial class EngineAudio : AudioStreamPlayer
{
    private const double MixRate = EngineSynth.Rate;

    private AudioStreamGeneratorPlayback? _playback;
    private EngineSynth? _synth;
    private Vector2[]? _buffer;
    private EngineSoundInput[]? _inputs;
    private EngineSoundData?[]? _soundData;
    private EngineDefinition[]? _engines;
    private double[]? _shiftAltitudes;
    private double[]? _profileMs;
    private int _profileCount;
    private int _profileFrames;
    private bool _cockpit;
    private bool _haveInputs;
    private double _altitude;
    private double _phaseProp;
    private double _phaseFiring;
    private double _noiseFiltered;

    private double _rpmTarget;
    private double _rpmTarget2;
    private bool _hasSecondEngine;
    private bool _flamedOut;
    private double _throttleTarget;
    private double _speedTarget;
    private double _rpm;
    private double _rpm2;
    private double _throttle;
    private double _speed;
    private double _phaseProp2;
    private double _phaseFiring2;

    private uint _noiseState = 0x9E3779B9u;

    public void Configure(AircraftDefinition aircraft, bool legacy, bool roarOff)
    {
        _synth = null;
        _haveInputs = false;
        string path = $"res://assets/aircraft/{aircraft.Id}/aircraft.json";
        if (legacy || !FileAccess.FileExists(path))
            return;

        try
        {
            var engines = aircraft.EngineUnits;
            var data = EngineSoundData.Parse(FileAccess.GetFileAsString(path), engines.Length);
            if (Array.TrueForAll(data, item => item is null))
                return;

            var diameters = new double[engines.Length];
            var pans = new double[engines.Length];
            var ratedRpms = new double[engines.Length];
            var shifts = new double[engines.Length];
            for (int i = 0; i < engines.Length; i++)
            {
                if (data[i] is { } sound && sound.IsJet != engines[i].IsJet)
                    throw new InvalidDataException($"engineSound layout does not match engine {engines[i].Id}.");
                diameters[i] = engines[i].PropellerDiameterM;
                pans[i] = Math.Clamp(engines[i].PositionBody.Y / 13, -0.55, 0.55);
                ratedRpms[i] = engines[i].MaxRpm;
                shifts[i] = engines[i].Gearbox is { GearCount: > 1 } gearbox
                    ? gearbox.ChangeoverAltitudeM(0) : 0;
            }
            _inputs = new EngineSoundInput[engines.Length];
            _engines = engines;
            _soundData = data;
            _shiftAltitudes = shifts;
            _buffer = new Vector2[4096];
            _synth = new EngineSynth(data, diameters, pans, ratedRpms, roarEnabled: !roarOff);
        }
        catch (Exception error) when (error is JsonException or InvalidDataException or InvalidOperationException)
        {
            GD.PushError($"Could not configure {aircraft.Id} engine sound: {error.Message}; using legacy audio.");
        }
    }

    public void Build(bool profile)
    {
        if (profile)
            _profileMs = new double[120];
        Stream = new AudioStreamGenerator
        {
            MixRate = (float)MixRate,
            BufferLength = 0.15f,
        };
        VolumeDb = -5.0f;
        Play();
        _playback = GetStreamPlayback() as AudioStreamGeneratorPlayback;
        if (_playback is null)
        {
            GD.PushWarning("Audio generator unavailable; running silent.");
        }
    }

    public void UpdateFrom(AircraftSimulator sim, double throttle, bool cockpit)
    {
        _speedTarget = sim.Telemetry.SpeedMs;
        if (_inputs is { } inputs && _synth is not null)
        {
            _cockpit = cockpit;
            _altitude = sim.State.Position.Z;
            for (int i = 0; i < inputs.Length; i++)
            {
                var engine = _engines![i];
                double maxMap = Math.Max(engine.MaxManifoldPressureInHg, engine.TakeoffManifoldPressureInHg);
                double manifold = sim.EngineManifoldPressureAt(i);
                double load = maxMap > 12 && _soundData![i] is { IsJet: false }
                    ? Math.Clamp((manifold - 12) / (maxMap - 12), 0, 1)
                    : throttle;
                bool burning = !sim.EngineFailedAt(i) && !sim.EngineFlamedOutAt(i)
                    && !sim.EngineWindmillingAt(i) && sim.State.FuelKg > 0;
                inputs[i] = new EngineSoundInput(sim.EngineRpmAt(i), load, sim.Damage.EngineDamageAt(i),
                    burning, sim.EngineFeatheredAt(i), _shiftAltitudes![i], manifold);
            }
            _haveInputs = true;
            return;
        }

        _rpmTarget = sim.EngineRpm;
        _throttleTarget = throttle;

        // A flamed-out turbojet (spec 0011 S3) has no combustion: drop the firing tone so
        // only the windmill/wind remains. Always false for a piston engine.
        _flamedOut = sim.EngineFlamedOutAt(0);

        // Two voices cover a twin exactly; for three or four engines the second voice
        // is the mean of the remaining engines (the generator mixes two oscillators).
        _hasSecondEngine = sim.EngineCount > 1;
        if (_hasSecondEngine)
        {
            double total = 0.0;
            for (int i = 1; i < sim.EngineCount; i++)
            {
                total += sim.EngineRpmAt(i);
            }

            _rpmTarget2 = total / (sim.EngineCount - 1);
        }
    }

    public override void _Process(double delta)
    {
        if (_playback is null)
        {
            return;
        }

        if (_synth is { } synth && _buffer is { } buffer)
        {
            long started = _profileMs is null ? 0 : Stopwatch.GetTimestamp();
            if (_haveInputs && _inputs is { } inputs)
            {
                synth.SetEnvironment(_speedTarget, _cockpit, delta);
                for (int i = 0; i < inputs.Length; i++)
                    synth.SetEngine(i, inputs[i], _speedTarget, _altitude, delta);
            }
            int available = Math.Min(_playback.GetFramesAvailable(), buffer.Length);
            for (int i = 0; i < available; i++)
            {
                synth.Next(out float left, out float right);
                buffer[i] = new Vector2(left, right);
            }
            if (available > 0)
                _playback.PushBuffer(buffer.AsSpan(0, available));
            if (available > 0 && _profileMs is { } timings)
            {
                timings[_profileCount++] = Stopwatch.GetElapsedTime(started).TotalMilliseconds;
                _profileFrames += available;
                if (_profileCount == timings.Length)
                    ReportProfile(timings);
            }
            return;
        }

        double blend = 1.0 - Math.Exp(-6.0 * delta);
        _rpm += (_rpmTarget - _rpm) * blend;
        _rpm2 += (_rpmTarget2 - _rpm2) * blend;
        _throttle += (_throttleTarget - _throttle) * blend;
        _speed += (_speedTarget - _speed) * blend;

        int frames = Math.Min(_playback.GetFramesAvailable(), 4096);
        if (frames <= 0)
        {
            return;
        }

        double propFrequency = Math.Max(10.0, _rpm / 60.0 * 3.0);
        double firingFrequency = Math.Max(15.0, _rpm / 60.0 * 6.0);
        double propFrequency2 = Math.Max(10.0, _rpm2 / 60.0 * 3.0);
        double firingFrequency2 = Math.Max(15.0, _rpm2 / 60.0 * 6.0);
        double engineAmplitude = 0.04 + 0.24 * _throttle;
        double windAmplitude = 0.015 + 0.11 * Math.Min(1.0, _speed / 160.0);
        double voiceScale = _hasSecondEngine ? 0.5 : 1.0;

        for (int i = 0; i < frames; i++)
        {
            _phaseProp = Fraction(_phaseProp + propFrequency / MixRate);
            _phaseFiring = Fraction(_phaseFiring + firingFrequency / MixRate);
            _phaseProp2 = Fraction(_phaseProp2 + propFrequency2 / MixRate);
            _phaseFiring2 = Fraction(_phaseFiring2 + firingFrequency2 / MixRate);

            double propTone = Math.Sin(2.0 * Math.PI * _phaseProp) * 0.55
                + Math.Sin(4.0 * Math.PI * _phaseProp) * 0.22;
            double firingPulse = Math.Sin(2.0 * Math.PI * _phaseFiring) * 0.20
                + Math.Sin(4.0 * Math.PI * _phaseFiring) * 0.08;
            if (_flamedOut)
            {
                firingPulse = 0.0;
            }

            double second = 0.0;
            if (_hasSecondEngine)
            {
                second = Math.Sin(2.0 * Math.PI * _phaseProp2) * 0.55
                    + Math.Sin(4.0 * Math.PI * _phaseProp2) * 0.22
                    + Math.Sin(2.0 * Math.PI * _phaseFiring2) * 0.20
                    + Math.Sin(4.0 * Math.PI * _phaseFiring2) * 0.08;
            }

            _noiseState ^= _noiseState << 13;
            _noiseState ^= _noiseState >> 17;
            _noiseState ^= _noiseState << 5;
            double white = _noiseState / (double)uint.MaxValue * 2.0 - 1.0;
            _noiseFiltered += (white - _noiseFiltered) * 0.06;

            double sample = ((propTone + firingPulse) * voiceScale + second * voiceScale)
                * engineAmplitude + _noiseFiltered * windAmplitude;
            sample = Math.Clamp(sample, -1.0, 1.0);

            _playback.PushFrame(new Vector2((float)sample, (float)sample));
        }

    }

    public override void _ExitTree()
    {
        if (_profileMs is { } timings && _profileCount > 0)
            ReportProfile(timings);
        Stop();
        _playback = null;
    }

    private void ReportProfile(double[] timings)
    {
        Array.Sort(timings, 0, _profileCount);
        GD.Print($"[engine-audio] voices={_inputs?.Length} fills={_profileCount} "
            + $"samples/fill={(double)_profileFrames / _profileCount:F0} "
            + $"p50-ms={timings[_profileCount / 2]:F3} p95-ms={timings[_profileCount * 95 / 100]:F3}");
        _profileMs = null;
    }

    private static double Fraction(double value) => value - Math.Floor(value);
}
