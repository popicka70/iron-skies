using System;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using FileAccess = Godot.FileAccess;

namespace IronSkies.Game;

/// <summary>
/// Player audio generator. Uses authored engine voices when available, layers the full
/// procedural Spitfire LF Mk IX soundscape for showcase opt-in aircraft, and retains the
/// generic firing/propeller oscillator for aircraft without audio data.
/// </summary>
public sealed partial class EngineAudio : AudioStreamPlayer
{
    private const double MixRate = EngineSynth.Rate;

    // Spec 0038: the showcase soundscape is synthesised on a worker thread that keeps the
    // generator buffer topped up, instead of up to ~0.7 ms of main-thread time a frame. Every
    // call into the synth (state, shots, hits, remote voices, sequences) holds _synthLock; the
    // worker holds it for one block of WorkerBlockFrames samples (~30 us) at a time. The
    // deterministic --record-audio path and --soundscape-main-thread (A/B diagnostic) keep the
    // original per-frame synthesis on the main thread.
    private const int WorkerBlockFrames = 64;
    private const int WorkerPollMs = 2;
    private static readonly bool s_soundscapeOnMainThread =
        Array.IndexOf(OS.GetCmdlineUserArgs(), "--soundscape-main-thread") >= 0;
    private readonly object _synthLock = new();
    private System.Threading.Thread? _worker;
    private volatile bool _workerStop;
    private long _workerBlocks;
    private int _workerMinFreeFrames = int.MaxValue;
    private int _workerMaxFreeFrames;
    // Underrun log (spec 0038): GetSkips() is polled by whichever thread fills the buffer and
    // every increase is printed with its time, so start-up and mid-flight underruns can be told
    // apart in either path.
    private int _skipsSeen;
    private long _playbackStartTimestamp;

    /// <summary>Per-aircraft opt-in for the full showcase soundscape (guns, airflow, mechanisms, damage, Doppler).</summary>
    public static bool UsesShowcaseSoundscape(string aircraftId) =>
        SpitfireAudioMath.IsShowcaseAircraftId(aircraftId);

    private AudioStreamGeneratorPlayback? _playback;
    private EngineSynth? _synth;
    private SpitfireSoundscapeSynth? _soundscape;
    private readonly CrewStationAudio _crewStationAudio = new();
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

    // Soundscape read-only edge trackers (preallocated, zero per-frame allocations).
    private readonly int[] _lastSlotFired = new int[16];
    private readonly SpitfireAudioMath.GunCalibre[] _slotCalibres = new SpitfireAudioMath.GunCalibre[16];
    private readonly double[] _slotPans = new double[16];
    private bool _weaponTrackerInit;
    private int _lastHitTotal;
    private double _lastPlayerHealth = -1.0;
    private SpitfireAudioFrameState _soundscapeState;
    private bool _haveSoundscapeState;
    private bool _haveSoundscapeEngines;
    private bool _headlessSilent;
    private int _tailwheelLegIndex = -1;
    private double _prevGroundSpeedMs;
    private bool _hasPrevGroundSpeed;
    private uint _prevAudioDetachedMask;
    private double _prevAudioFlutterFatigue;
    private double _flutterAudioHoldSec;
    private bool _audioDamageTrackerInit;

    // Optional deterministic WAV recorder (for --record-audio showcase captures; never touches OS audio).
    private FileStream? _wavStream;
    private BinaryWriter? _wavWriter;
    private byte[]? _wavByteBuf;
    private int _wavFramesWritten;
    private int _wavTargetFrames;
    private string? _wavPath;
    private double _wavFrameRemainder;

    private double _rpmTarget, _rpmTarget2, _throttleTarget, _speedTarget;
    private bool _hasSecondEngine, _flamedOut;
    private double _rpm, _rpm2, _throttle, _speed, _phaseProp2, _phaseFiring2;

    private uint _noiseState = 0x9E3779B9u;

    public bool HasShowcaseSoundscape => _soundscape is not null;
    public bool IsRecording => _wavWriter is not null;
    public bool RecordingCompleted => _wavTargetFrames > 0 && _wavFramesWritten >= _wavTargetFrames;

    /// <summary>Triggers a single defensive machine-gun shot through the showcase soundscape (zero-alloc).</summary>
    public void TriggerPlayerGunnerShot(string gunName, double projectileMassKg, double stereoPan)
    {
        if (_headlessSilent)
        {
            return;
        }

        if (_soundscape is not null && _soundscape.Profile.HasForwardGuns)
        {
            SpitfireAudioMath.GunCalibre calibre = SpitfireAudioMath.ClassifyGunCalibre(0, gunName, projectileMassKg);
            lock (_synthLock)
            {
                _soundscape.TriggerGunShot(calibre, stereoPan);
            }
            return;
        }

        float caliberMm = InferCaliberMmFromAudio(gunName, projectileMassKg);
        lock (_synthLock)
        {
            _crewStationAudio.PlayCue(GunnerAudioCue.BreechShot, caliberMm, (float)stereoPan);
        }
    }

    /// <summary>
    /// Configures station-aware interior attenuation, longitudinal engine distance shift, and
    /// open-slipstream wind roar for non-pilot crew stations (Spec 0095 Step 7, zero-alloc).
    /// </summary>
    public void SetCrewStationAcoustics(
        bool inInteriorStation,
        bool isOpenSlipstream,
        float stationBodyX,
        float stationBodyY,
        float iasMs)
    {
        if (_headlessSilent)
        {
            return;
        }

        lock (_synthLock)
        {
            _crewStationAudio.SetAcoustics(
                inInteriorStation, isOpenSlipstream, stationBodyX, stationBodyY, iasMs);
        }
    }

    /// <summary>
    /// Drives subtle procedural hydraulic/electric turret drive hum scaled smoothly by |omega|
    /// when slewing a powered turret (Spec 0095 Step 7, zero-alloc).
    /// </summary>
    public void UpdateTurretMotorHum(bool powered, float angularSpeedDegPerSec, bool activeInStation)
    {
        if (_headlessSilent)
        {
            return;
        }

        lock (_synthLock)
        {
            _crewStationAudio.UpdateTurretMotorHum(powered, angularSpeedDegPerSec, activeInStation);
        }
    }

    /// <summary>
    /// Plays one diegetic gunner station mechanical or weapon cue (breech shot, brass clink,
    /// rate-limited ~5 Hz interrupter solenoid dead-click, drum reload, or overheat stop). Zero-alloc.
    /// </summary>
    public void PlayGunnerStationCue(GunnerAudioCue cue, float caliberMm = 12.7f)
    {
        if (_headlessSilent)
        {
            return;
        }

        lock (_synthLock)
        {
            _crewStationAudio.PlayCue(cue, caliberMm, 0.0f);
        }
    }

    /// <summary>Plays one diegetic gunner station cue with explicit stereo pan in [-0.85, +0.85]. Zero-alloc.</summary>
    public void PlayGunnerStationCue(GunnerAudioCue cue, float caliberMm, float stereoPan)
    {
        if (_headlessSilent)
        {
            return;
        }

        lock (_synthLock)
        {
            _crewStationAudio.PlayCue(cue, caliberMm, stereoPan);
        }
    }

    private static float InferCaliberMmFromAudio(string gunName, double projectileMassKg)
    {
        SpitfireAudioMath.GunCalibre cal = SpitfireAudioMath.ClassifyGunCalibre(0, gunName, projectileMassKg);
        return cal switch
        {
            SpitfireAudioMath.GunCalibre.Cannon30mm => 30.0f,
            SpitfireAudioMath.GunCalibre.Hispano20mm => 20.0f,
            SpitfireAudioMath.GunCalibre.Browning50 => 12.7f,
            _ => 7.7f,
        };
    }

    public void Configure(AircraftDefinition aircraft, bool legacy, bool roarOff, bool allowShowcaseSoundscape = true)
    {
        // The worker renders the current synth; stop it before replacing it (respawn in MP).
        StopSoundscapeWorker();
        ConfigureVoices(aircraft, legacy, roarOff, allowShowcaseSoundscape);
        StartSoundscapeWorker();
    }

    private void ConfigureVoices(AircraftDefinition aircraft, bool legacy, bool roarOff, bool allowShowcaseSoundscape)
    {
        _synth = null;
        _soundscape = null;
        _haveInputs = false;
        _haveSoundscapeState = false;
        _haveSoundscapeEngines = false;
        _weaponTrackerInit = false;
        _lastHitTotal = 0;
        _lastPlayerHealth = -1.0;
        _tailwheelLegIndex = -1;
        _hasPrevGroundSpeed = false;
        _prevGroundSpeedMs = 0.0;
        _prevAudioDetachedMask = 0u;
        _prevAudioFlutterFatigue = 0.0;
        _flutterAudioHoldSec = 0.0;
        _audioDamageTrackerInit = false;
        lock (_synthLock)
        {
            _crewStationAudio.Reset();
            if (aircraft.EngineUnits.Length > 0)
            {
                double sumX = 0.0;
                for (int i = 0; i < aircraft.EngineUnits.Length; i++)
                {
                    sumX += aircraft.EngineUnits[i].PositionBody.X;
                }
                _crewStationAudio.SetEngineReferenceX((float)(sumX / aircraft.EngineUnits.Length));
            }
        }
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
                if (data[i] is { } sound && (sound.IsJet != engines[i].IsJet || sound.IsRocket != engines[i].IsRocket))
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

            if (allowShowcaseSoundscape && UsesShowcaseSoundscape(aircraft.Id) && engines.Length >= 1)
            {
                SpitfireAudioMath.FleetSoundscapeProfile profile = SpitfireAudioMath.BuildFleetProfile(aircraft, data);
                _soundscape = new SpitfireSoundscapeSynth(data, diameters, pans, ratedRpms, in profile, roarEnabled: !roarOff);
                int slotCount = Math.Min(aircraft.Weapons.Length, _slotCalibres.Length);
                for (int s = 0; s < slotCount; s++)
                {
                    WeaponDefinition w = aircraft.Weapons[s];
                    _slotCalibres[s] = SpitfireAudioMath.ClassifyGunCalibre(s, w.Name, w.ProjectileMassKg);
                    _slotPans[s] = SpitfireAudioMath.ComputeWeaponSlotPan(
                        aircraft.Id, s, w.MuzzleOffsetBody.Y, aircraft.WingSpanM);
                }
                if (!profile.IsTricycleGear)
                {
                    for (int g = 0; g < aircraft.GearLegs.Length; g++)
                    {
                        if (!aircraft.GearLegs[g].IsMainLeg)
                        {
                            _tailwheelLegIndex = g;
                            break;
                        }
                    }
                }
            }
            else
            {
                _synth = new EngineSynth(data, diameters, pans, ratedRpms, roarEnabled: !roarOff);
            }
        }
        catch (Exception error) when (error is JsonException or InvalidDataException or InvalidOperationException)
        {
            GD.PushError($"Could not configure {aircraft.Id} engine sound: {error.Message}; using legacy audio.");
        }
    }

    public void Build(bool profile, string? recordWavPath = null, double recordSeconds = 0.0)
    {
        if (profile)
            _profileMs = new double[120];

        // Route onto documented bus layout (game/default_bus_layout.tres).
        // Master carries the safety AudioEffectLimiter (-0.5 dB ceiling).
        if (_soundscape is not null)
        {
            Bus = "Master";
            VolumeDb = 0.0f;
        }
        else
        {
            Bus = AudioServer.GetBusIndex("Engine") >= 0 ? "Engine" : "Master";
            VolumeDb = -5.0f;
        }

        if (!string.IsNullOrWhiteSpace(recordWavPath) && recordSeconds > 0.0)
        {
            OpenWavRecorder(recordWavPath, recordSeconds);
        }

        // Keep headless test/gate runs completely silent and zero-CPU unless explicitly
        // profiling (--profile-engine-audio) or recording (--record-audio).
        bool headless = string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase);
        if (headless && !profile && _wavWriter is null)
        {
            _headlessSilent = true;
            _playback = null;
            SetProcess(false);
            return;
        }

        _headlessSilent = false;
        if (_wavWriter is not null && headless)
        {
            // Headless WAV recording steps directly into the WAV writer without needing a dummy playback buffer.
            _playback = null;
            return;
        }

        Stream = new AudioStreamGenerator
        {
            MixRate = (float)MixRate,
            BufferLength = 0.15f,
        };
        Play();
        _playbackStartTimestamp = Stopwatch.GetTimestamp();
        _skipsSeen = 0;
        _playback = GetStreamPlayback() as AudioStreamGeneratorPlayback;
        if (_playback is null)
        {
            GD.PushWarning("Audio generator unavailable; running silent.");
        }
        StartSoundscapeWorker();
    }

    public void BeginStartupSequence()
    {
        lock (_synthLock)
        {
            _soundscape?.BeginStartupSequence();
        }
    }

    public void BeginShutdownSequence(double initialRpm = 700.0)
    {
        lock (_synthLock)
        {
            _soundscape?.BeginShutdownSequence(initialRpm);
        }
    }

    public void TriggerAirframeHit(double bodyY, double strength = 1.0)
    {
        lock (_synthLock)
        {
            _soundscape?.TriggerAirframeHit(bodyY, strength);
        }
    }

    public void UpdateRemoteAircraft(int slot, in RemoteAircraftAudioState remote, double delta)
    {
        if (_soundscape is not null && _haveSoundscapeState && !_headlessSilent)
        {
            lock (_synthLock)
            {
                _soundscape.SetRemoteAircraft(slot, remote, _soundscapeState, delta);
            }
        }
    }

    public void ClearRemoteAircraftFrom(int startSlot)
    {
        if (_soundscape is not null && !_headlessSilent)
        {
            lock (_synthLock)
            {
                _soundscape.ClearRemoteAircraftFrom(startSlot);
            }
        }
    }

    /// <summary>
    /// Full showcase soundscape update (read-only on simulator, weapons, target, and camera).
    /// Falls back to <see cref="UpdateFrom"/> automatically for aircraft without the showcase soundscape.
    /// </summary>
    public void UpdateSoundscape(
        AircraftSimulator sim,
        double throttle,
        bool cockpit,
        double canopyOpenFraction,
        DamageTarget? playerTarget,
        Vec3 listenerPosEnu,
        Vec3 listenerVelEnu,
        Vec3 listenerRightEnu)
    {
        if (_headlessSilent)
            return;

        if (_soundscape is null || _engines is null || _soundData is null || _shiftAltitudes is null)
        {
            UpdateFrom(sim, throttle, cockpit);
            return;
        }

        // 1. Sync weapon shot audio 1:1 to authoritative round spawns (read-only).
        // Skip cleanly on unarmed / turret-only aircraft with no pilot-fired forward guns.
        WeaponSystem weapons = sim.Weapons;
        int slots = _soundscape.Profile.HasForwardGuns ? Math.Min(weapons.SlotCount, _lastSlotFired.Length) : 0;
        if (slots > 0)
        {
            if (!_weaponTrackerInit)
            {
                for (int s = 0; s < slots; s++)
                {
                    _lastSlotFired[s] = weapons.SlotFiredCount(s);
                }
                _weaponTrackerInit = true;
            }
            else
            {
                for (int s = 0; s < slots; s++)
                {
                    int now = weapons.SlotFiredCount(s);
                    int deltaShots = now - _lastSlotFired[s];
                    if (deltaShots < 0)
                    {
                        _lastSlotFired[s] = now;
                        continue;
                    }
                    int emit = Math.Min(deltaShots, 2); // Cap catch-up on frame hitch to avoid burst stack
                    if (emit > 0)
                    {
                        lock (_synthLock)
                        {
                            for (int k = 0; k < emit; k++)
                            {
                                _soundscape.TriggerGunShot(_slotCalibres[s], _slotPans[s]);
                            }
                        }
                    }
                    _lastSlotFired[s] = now;
                }
            }
        }

        // 2. Sync own-airframe impact clangs to recorded ballistic hit points (or health drop fallback).
        if (playerTarget is not null)
        {
            int hitTotal = playerTarget.HitPointTotal;
            if (hitTotal < _lastHitTotal)
            {
                _lastHitTotal = hitTotal;
            }
            else if (hitTotal > _lastHitTotal)
            {
                int newHits = Math.Min(hitTotal - _lastHitTotal, 4);
                int count = playerTarget.HitPointCount;
                for (int h = 0; h < newHits; h++)
                {
                    double bodyY = count > 0
                        ? playerTarget.HitPointBody((hitTotal - 1 - h) % Math.Max(1, count)).Y
                        : 0.0;
                    lock (_synthLock)
                    {
                        _soundscape.TriggerAirframeHit(bodyY);
                    }
                }
                _lastHitTotal = hitTotal;
            }
        }
        if (_lastPlayerHealth >= 0.0 && sim.Health < _lastPlayerHealth - 1.5
            && (playerTarget is null || playerTarget.HitPointTotal == _lastHitTotal))
        {
            lock (_synthLock)
            {
                _soundscape.TriggerAirframeHit(0.0, strength: 0.85);
            }
        }
        _lastPlayerHealth = sim.Health;

        // 3. Snapshot read-only flight, mechanism, damage, and propagation state.
        bool inCrewStation = _crewStationAudio.InInteriorStation;
        bool openCrewSlipstream = _crewStationAudio.IsOpenSlipstream;
        bool effectiveCockpit = cockpit || inCrewStation;
        double effectiveCanopyOpen = inCrewStation
            ? (openCrewSlipstream ? Math.Max(canopyOpenFraction, 0.55) : 0.0)
            : canopyOpenFraction;
        if (inCrewStation && !cockpit)
        {
            listenerPosEnu = sim.State.Position;
            listenerVelEnu = sim.State.VelocityEnu;
            listenerRightEnu = sim.State.Orientation.Rotate(Vec3.UnitY);
        }

        FlightTelemetry tel = sim.Telemetry;
        AirframeDamageState af = sim.AirframeDamage;
        AirframeDamageEventFlags dmgEvents = af.ConsumeAudioEvents();
        uint detachedMask = af.DetachedMask;
        bool newlyDetached = _audioDamageTrackerInit && (detachedMask & ~_prevAudioDetachedMask) != 0u;
        _prevAudioDetachedMask = detachedMask;
        if (newlyDetached || (dmgEvents & AirframeDamageEventFlags.SparYieldCrack) != 0)
        {
            lock (_synthLock) _soundscape.TriggerSparCrack(detached: newlyDetached);
        }
        if ((dmgEvents & AirframeDamageEventFlags.CableSnapped) != 0)
        {
            lock (_synthLock) _soundscape.TriggerCableSnap();
        }
        if ((dmgEvents & AirframeDamageEventFlags.FlutterOnset) != 0
            || (_audioDamageTrackerInit && af.FlutterFatigue > _prevAudioFlutterFatigue + 1e-5))
        {
            _flutterAudioHoldSec = 0.45;
        }
        else if (_flutterAudioHoldSec > 0.0)
        {
            _flutterAudioHoldSec = Math.Max(0.0, _flutterAudioHoldSec - (1.0 / 60.0));
        }
        _prevAudioFlutterFatigue = af.FlutterFatigue;
        _audioDamageTrackerInit = true;
        double flutterIntensity = _flutterAudioHoldSec > 0.0
            ? Math.Clamp(0.45 + af.FlutterFatigue * 0.55, 0.0, 1.0)
            : (af.FlutterFatigue > 0.25 && tel.SpeedMs > 60.0 ? Math.Clamp((af.FlutterFatigue - 0.25) * 0.65, 0.0, 0.65) : 0.0);
        // Unlatched active fire intensity driven by MaxFireIntensity() (stops cleanly upon extinguishment).
        double activeFire = af.IsIntact ? sim.Damage.Fire : af.MaxFireIntensity();
        bool extDischarging = af.EngineExtinguisherActiveMask != 0;

        if (_soundscape.Profile.IsSpitfireShowcase)
        {
            EngineDefinition engine = _engines[0];
            double maxMap = Math.Max(engine.MaxManifoldPressureInHg, engine.TakeoffManifoldPressureInHg);
            double manifold = sim.EngineManifoldPressureAt(0);
            double load = maxMap > 12 && _soundData[0] is { IsDirectThrust: false }
                ? Math.Clamp((manifold - 12) / (maxMap - 12), 0, 1)
                : throttle;
            bool burning = sim.EngineIgnitionEnabledAt(0) && !sim.EngineStartingAt(0) && !sim.EngineBlipCutAt(0)
                && !sim.EngineFailedAt(0) && !sim.EngineFlamedOutAt(0)
                && !sim.EngineWindmillingAt(0) && sim.State.FuelKg > 0;

            _soundscapeState = new SpitfireAudioFrameState(
                Rpm: sim.EngineRpmAt(0),
                Load: load,
                ManifoldInHg: manifold,
                SpeedMs: tel.SpeedMs,
                AltitudeM: sim.State.Position.Z,
                DensityKgM3: tel.DensityKgM3,
                Mach: tel.Mach,
                CriticalMach: sim.Definition.CriticalMach,
                LoadFactorG: tel.LoadFactorG,
                DynamicPressurePa: tel.DynamicPressurePa,
                BuffetIntensity: tel.BuffetIntensity,
                EngineDamage: sim.Damage.EngineDamageAt(0),
                FireIntensity: activeFire,
                CoolantC: sim.CoolantC,
                Burning: burning,
                Feathered: sim.EngineFeatheredAt(0),
                EngineSeized: sim.Damage.EngineSeized || sim.EngineFailedAt(0),
                OnGround: tel.OnGround,
                CockpitView: effectiveCockpit,
                CanopyOpenFraction: effectiveCanopyOpen,
                GearPosition: sim.GearPosition,
                FlapPosition: sim.FlapPosition,
                ShiftAltitudeM: _shiftAltitudes[0],
                AircraftPos: sim.State.Position,
                AircraftVel: sim.State.VelocityEnu,
                ListenerPos: listenerPosEnu,
                ListenerVel: listenerVelEnu,
                ListenerRight: listenerRightEnu,
                ThermalWear: sim.EngineThermalWearAt(0),
                MinOilPressurePsi: burning ? sim.EngineOilPressurePsiAt(0) : 60.0,
                DeadCylinders: sim.EngineDeadCylindersAt(0),
                FlutterIntensity: flutterIntensity,
                ExtinguisherDischarging: extDischarging);
            _haveSoundscapeEngines = false;
            _haveSoundscapeState = true;
            return;
        }

        // Fleet multi-engine / jet / single-engine showcase snapshot (zero allocations).
        double rpmSum = 0.0;
        double loadSum = 0.0;
        double mapSum = 0.0;
        double maxDamage = 0.0;
        double maxCoolant = 0.0;
        double maxThermalWear = 0.0;
        double minOilPsi = 60.0;
        int maxDeadCylinders = 0;
        bool anyBurning = false;
        bool anySeized = sim.Damage.EngineSeized;
        bool allFeathered = true;
        int engineCount = _engines.Length;
        for (int i = 0; i < engineCount; i++)
        {
            EngineDefinition eng = _engines[i];
            double maxMap = Math.Max(eng.MaxManifoldPressureInHg, eng.TakeoffManifoldPressureInHg);
            double manifold = sim.EngineManifoldPressureAt(i);
            double load = maxMap > 12 && _soundData[i] is { IsDirectThrust: false }
                ? Math.Clamp((manifold - 12) / (maxMap - 12), 0, 1)
                : throttle;
            bool failed = sim.EngineFailedAt(i);
            bool burning = sim.EngineIgnitionEnabledAt(i) && !sim.EngineStartingAt(i) && !sim.EngineBlipCutAt(i)
                && !failed && !sim.EngineFlamedOutAt(i)
                && !sim.EngineWindmillingAt(i) && sim.State.FuelKg > 0;
            bool feathered = sim.EngineFeatheredAt(i);
            double dmg = failed ? Math.Max(sim.Damage.EngineDamageAt(i), 1.0) : sim.Damage.EngineDamageAt(i);
            double rpm = sim.EngineRpmAt(i);
            double coolant = sim.EngineCoolantAt(i);
            double wear = sim.EngineThermalWearAt(i);
            int deadCyls = sim.EngineDeadCylindersAt(i);

            if (_inputs is not null && i < _inputs.Length)
            {
                _inputs[i] = new EngineSoundInput(rpm, load, dmg, burning, feathered, _shiftAltitudes[i], manifold);
            }

            rpmSum += rpm;
            loadSum += load;
            mapSum += manifold;
            if (dmg > maxDamage) maxDamage = dmg;
            if (coolant > maxCoolant) maxCoolant = coolant;
            if (wear > maxThermalWear) maxThermalWear = wear;
            if (deadCyls > maxDeadCylinders) maxDeadCylinders = deadCyls;
            if (burning)
            {
                anyBurning = true;
                if (!eng.IsJet && !eng.IsRocket)
                {
                    double oilPsi = sim.EngineOilPressurePsiAt(i);
                    if (oilPsi < minOilPsi) minOilPsi = oilPsi;
                }
            }
            if (failed || sim.Damage.EngineSeizedFor(i)) anySeized = true;
            if (!feathered) allFeathered = false;
        }

        double brakeFraction = 0.0;
        if (tel.OnGround && tel.SpeedMs > 1.2)
        {
            if (_hasPrevGroundSpeed)
            {
                double decelProxy = _prevGroundSpeedMs - tel.SpeedMs;
                if (decelProxy > 0.03)
                {
                    brakeFraction = Math.Clamp((decelProxy - 0.03) / 0.14, 0.0, 1.0);
                }
            }
            _prevGroundSpeedMs = tel.SpeedMs;
            _hasPrevGroundSpeed = true;
        }
        else
        {
            _hasPrevGroundSpeed = false;
        }

        double tailwheelLoad = 0.0;
        if (_tailwheelLegIndex >= 0 && _tailwheelLegIndex < sim.GearLegCount && tel.OnGround)
        {
            double refLoadN = Math.Max(1000.0, sim.Definition.MassKg * 1.5);
            tailwheelLoad = Math.Clamp(sim.LastGearNormalLoadAt(_tailwheelLegIndex) / refLoadN, 0.0, 1.0);
        }

        _soundscapeState = new SpitfireAudioFrameState(
            Rpm: rpmSum / engineCount,
            Load: loadSum / engineCount,
            ManifoldInHg: mapSum / engineCount,
            SpeedMs: tel.SpeedMs,
            AltitudeM: sim.State.Position.Z,
            DensityKgM3: tel.DensityKgM3,
            Mach: tel.Mach,
            CriticalMach: sim.Definition.CriticalMach,
            LoadFactorG: tel.LoadFactorG,
            DynamicPressurePa: tel.DynamicPressurePa,
            BuffetIntensity: tel.BuffetIntensity,
            EngineDamage: maxDamage,
            FireIntensity: activeFire,
            CoolantC: maxCoolant,
            Burning: anyBurning,
            Feathered: allFeathered,
            EngineSeized: anySeized,
            OnGround: tel.OnGround,
            CockpitView: effectiveCockpit,
            CanopyOpenFraction: effectiveCanopyOpen,
            GearPosition: sim.GearPosition,
            FlapPosition: sim.FlapPosition,
            ShiftAltitudeM: _shiftAltitudes[0],
            AircraftPos: sim.State.Position,
            AircraftVel: sim.State.VelocityEnu,
            ListenerPos: listenerPosEnu,
            ListenerVel: listenerVelEnu,
            ListenerRight: listenerRightEnu,
            BrakeFraction: brakeFraction,
            TailwheelLoadFraction: tailwheelLoad,
            DiveSirenEnabled: sim.DiveBrakes.HasDiveSiren,
            DiveBrakeFraction: sim.DiveBrakes.HasDiveSiren ? sim.DiveBrakes.DeployFraction : 0.0,
            ThermalWear: maxThermalWear,
            MinOilPressurePsi: minOilPsi,
            DeadCylinders: maxDeadCylinders,
            FlutterIntensity: flutterIntensity,
            ExtinguisherDischarging: extDischarging);
        _haveSoundscapeEngines = _inputs is not null;
        _haveSoundscapeState = true;
    }

    public void UpdateFrom(AircraftSimulator sim, double throttle, bool cockpit)
    {
        if (_headlessSilent)
            return;

        if (_soundscape is not null)
        {
            bool inCrewStation = _crewStationAudio.InInteriorStation;
            bool openCrewSlipstream = _crewStationAudio.IsOpenSlipstream;
            bool effectiveCockpit = cockpit || inCrewStation;
            double effectiveCanopy = inCrewStation
                ? (openCrewSlipstream ? 0.55 : 0.0)
                : (cockpit ? 0.0 : 1.0);
            UpdateSoundscape(
                sim, throttle, effectiveCockpit,
                canopyOpenFraction: effectiveCanopy,
                playerTarget: null,
                listenerPosEnu: sim.State.Position,
                listenerVelEnu: sim.State.VelocityEnu,
                listenerRightEnu: new Vec3(1.0, 0.0, 0.0));
            return;
        }

        _speedTarget = sim.Telemetry.SpeedMs;
        if (_inputs is { } inputs && _synth is not null)
        {
            _cockpit = cockpit || _crewStationAudio.InInteriorStation;
            _altitude = sim.State.Position.Z;
            for (int i = 0; i < inputs.Length; i++)
            {
                var engine = _engines![i];
                double maxMap = Math.Max(engine.MaxManifoldPressureInHg, engine.TakeoffManifoldPressureInHg);
                double manifold = sim.EngineManifoldPressureAt(i);
                double load = maxMap > 12 && _soundData![i] is { IsDirectThrust: false }
                    ? Math.Clamp((manifold - 12) / (maxMap - 12), 0, 1)
                    : throttle;
                bool burning = sim.EngineIgnitionEnabledAt(i) && !sim.EngineStartingAt(i) && !sim.EngineBlipCutAt(i)
                    && !sim.EngineFailedAt(i) && !sim.EngineFlamedOutAt(i)
                    && !sim.EngineWindmillingAt(i) && sim.State.FuelKg > 0;
                inputs[i] = new EngineSoundInput(sim.EngineRpmAt(i), load, sim.Damage.EngineDamageAt(i),
                    burning, sim.EngineFeatheredAt(i), _shiftAltitudes![i], manifold);
            }
            _haveInputs = true;
            return;
        }

        _rpmTarget = sim.EngineRpm;
        _throttleTarget = throttle;
        _flamedOut = sim.EngineFlamedOutAt(0);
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
        if (_headlessSilent)
        {
            return;
        }

        // Showcase soundscape path (all 26 fleet aircraft; Spitfire LF Mk IX bit-identical).
        if (_soundscape is { } soundscape && _buffer is { } ssBuffer)
        {
            long started = _profileMs is null || _worker is not null ? 0 : Stopwatch.GetTimestamp();
            if (_haveSoundscapeState)
            {
                lock (_synthLock)
                {
                    if (!soundscape.Profile.IsSpitfireShowcase && _haveSoundscapeEngines && _inputs is { } ssInputs)
                    {
                        soundscape.SetState(_soundscapeState, ssInputs, delta);
                    }
                    else
                    {
                        soundscape.SetState(_soundscapeState, delta);
                    }
                }
            }

            // The worker thread synthesises the samples (spec 0038).
            if (_worker is not null)
            {
                return;
            }

            // Deterministic WAV capture driven directly by simulation frame delta when --record-audio is active.
            if (_wavWriter is not null && !RecordingCompleted)
            {
                double exactFrames = Math.Clamp(delta, 0.001, 0.05) * MixRate + _wavFrameRemainder;
                int want = Math.Min((int)exactFrames, Math.Min(ssBuffer.Length, _wavTargetFrames - _wavFramesWritten));
                _wavFrameRemainder = exactFrames - (int)exactFrames;
                if (want > 0)
                {
                    for (int i = 0; i < want; i++)
                    {
                        soundscape.Next(out float l, out float r);
                        _crewStationAudio.ProcessSample(ref l, ref r);
                        ssBuffer[i] = new Vector2(l, r);
                    }
                    WriteWavFrames(ssBuffer, want);
                    if (_playback is not null)
                    {
                        int pushCount = Math.Min(want, _playback.GetFramesAvailable());
                        if (pushCount > 0)
                        {
                            _playback.PushBuffer(ssBuffer.AsSpan(0, pushCount));
                        }
                    }
                    if (RecordingCompleted)
                    {
                        CloseWavRecorder();
                    }
                }
                return;
            }

            if (_playback is null)
            {
                return;
            }

            int avail = Math.Min(_playback.GetFramesAvailable(), ssBuffer.Length);
            for (int i = 0; i < avail; i++)
            {
                soundscape.Next(out float l, out float r);
                _crewStationAudio.ProcessSample(ref l, ref r);
                ssBuffer[i] = new Vector2(l, r);
            }
            if (avail > 0)
                _playback.PushBuffer(ssBuffer.AsSpan(0, avail));
            LogNewSkips(_playback, "main-thread");
            if (avail > 0 && _profileMs is { } ssTimings)
            {
                ssTimings[_profileCount++] = Stopwatch.GetElapsedTime(started).TotalMilliseconds;
                _profileFrames += avail;
                if (_profileCount == ssTimings.Length)
                    ReportProfile(ssTimings);
            }
            return;
        }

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
            lock (_synthLock)
            {
                for (int i = 0; i < available; i++)
                {
                    synth.Next(out float left, out float right);
                    _crewStationAudio.ProcessSample(ref left, ref right);
                    buffer[i] = new Vector2(left, right);
                }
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

            float sampleL = (float)sample;
            float sampleR = (float)sample;
            _crewStationAudio.ProcessSample(ref sampleL, ref sampleR);
            _playback.PushFrame(new Vector2(sampleL, sampleR));
        }
    }

    public override void _ExitTree()
    {
        if (_worker is null && _soundscape is not null && _playback is not null)
        {
            GD.Print($"[engine-audio] soundscape main-thread fill: skips={_playback.GetSkips()}");
        }
        StopSoundscapeWorker();
        if (_profileMs is { } timings && _profileCount > 0)
            ReportProfile(timings);
        CloseWavRecorder();
        Stop();
        _playback = null;
    }

    /// <summary>Prints every increase of the playback's underrun count (rare; allocates only then).</summary>
    private void LogNewSkips(AudioStreamGeneratorPlayback playback, string path)
    {
        int skips = playback.GetSkips();
        if (skips <= _skipsSeen)
        {
            return;
        }
        double seconds = Stopwatch.GetElapsedTime(_playbackStartTimestamp).TotalSeconds;
        double unixMs = (DateTime.UtcNow - DateTime.UnixEpoch).TotalMilliseconds;
        GD.Print(FormattableString.Invariant(
            $"[engine-audio] {path} underrun skips {_skipsSeen} -> {skips} at t={seconds:F2} s after playback start (unix_ms={unixMs:F0})"));
        _skipsSeen = skips;
    }

    private void StartSoundscapeWorker()
    {
        if (_worker is not null || s_soundscapeOnMainThread || _headlessSilent || _wavWriter is not null
            || _soundscape is null || _playback is null)
        {
            return;
        }

        _workerStop = false;
        _workerBlocks = 0;
        _workerMinFreeFrames = int.MaxValue;
        _workerMaxFreeFrames = 0;
        _worker = new System.Threading.Thread(SoundscapeWorkerLoop)
        {
            IsBackground = true,
            Name = "IronSkies soundscape",
        };
        _worker.Start();
    }

    private void StopSoundscapeWorker()
    {
        if (_worker is null)
        {
            return;
        }

        _workerStop = true;
        _worker.Join();
        _worker = null;
        GD.Print(FormattableString.Invariant(
            $"[engine-audio] soundscape worker stopped: blocks={_workerBlocks} frames/block={WorkerBlockFrames} ")
            + FormattableString.Invariant(
            $"free frames min/max={(_workerMinFreeFrames == int.MaxValue ? -1 : _workerMinFreeFrames)}/{_workerMaxFreeFrames} skips={_playback?.GetSkips() ?? 0}"));
    }

    /// <summary>
    /// Worker thread (spec 0038): every <see cref="WorkerPollMs"/> ms, tops the generator buffer
    /// up in blocks of <see cref="WorkerBlockFrames"/> samples, keeping it as full as the
    /// main-thread fill did (same latency). The playback's ring buffer has one producer (this
    /// thread) and one consumer (Godot's mixer). Allocation-free after start.
    /// </summary>
    private void SoundscapeWorkerLoop()
    {
        AudioStreamGeneratorPlayback? playback = _playback;
        var block = new Vector2[WorkerBlockFrames];
        bool primed = false; // buffer statistics start once the initial fill is done
        while (!_workerStop && playback is not null)
        {
            int free = playback.GetFramesAvailable();
            primed |= free < WorkerBlockFrames;
            if (primed)
            {
                _workerMinFreeFrames = Math.Min(_workerMinFreeFrames, free);
                _workerMaxFreeFrames = Math.Max(_workerMaxFreeFrames, free);
            }
            while (free >= WorkerBlockFrames && !_workerStop)
            {
                long started = _profileMs is null ? 0 : Stopwatch.GetTimestamp();
                lock (_synthLock)
                {
                    SpitfireSoundscapeSynth? synth = _soundscape;
                    if (synth is null)
                    {
                        break;
                    }
                    for (int i = 0; i < WorkerBlockFrames; i++)
                    {
                        synth.Next(out float l, out float r);
                        _crewStationAudio.ProcessSample(ref l, ref r);
                        block[i] = new Vector2(l, r);
                    }
                }
                playback.PushBuffer(block.AsSpan());
                free -= WorkerBlockFrames;
                _workerBlocks++;
                if (_profileMs is { } timings)
                {
                    timings[_profileCount++] = Stopwatch.GetElapsedTime(started).TotalMilliseconds;
                    _profileFrames += WorkerBlockFrames;
                    if (_profileCount == timings.Length)
                        ReportProfile(timings);
                }
            }
            LogNewSkips(playback, "worker");
            System.Threading.Thread.Sleep(WorkerPollMs);
        }
    }

    private void OpenWavRecorder(string path, double seconds)
    {
        string? dir = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(dir))
            Directory.CreateDirectory(dir);
        _wavPath = path;
        _wavTargetFrames = Math.Max(1, (int)Math.Round(seconds * MixRate));
        _wavFramesWritten = 0;
        _wavFrameRemainder = 0.0;
        _wavByteBuf = new byte[4096 * 4];
        _wavStream = File.Create(path);
        _wavWriter = new BinaryWriter(_wavStream);
        // Write placeholder RIFF/WAVE header (updated with exact frame count on close).
        _wavWriter.Write("RIFF"u8);
        _wavWriter.Write(36 + _wavTargetFrames * 4);
        _wavWriter.Write("WAVEfmt "u8);
        _wavWriter.Write(16);
        _wavWriter.Write((short)1);
        _wavWriter.Write((short)2);
        _wavWriter.Write((int)MixRate);
        _wavWriter.Write((int)MixRate * 4);
        _wavWriter.Write((short)4);
        _wavWriter.Write((short)16);
        _wavWriter.Write("data"u8);
        _wavWriter.Write(_wavTargetFrames * 4);
        _soundscape?.ResetMeter();
    }

    private void WriteWavFrames(Vector2[] buf, int count)
    {
        if (_wavWriter is null || _wavByteBuf is null)
            return;
        int bytes = count * 4;
        for (int i = 0; i < count; i++)
        {
            short l = (short)Math.Round(Math.Clamp(buf[i].X, -1.0f, 1.0f) * short.MaxValue);
            short r = (short)Math.Round(Math.Clamp(buf[i].Y, -1.0f, 1.0f) * short.MaxValue);
            int o = i * 4;
            _wavByteBuf[o] = (byte)(l & 0xFF);
            _wavByteBuf[o + 1] = (byte)((l >> 8) & 0xFF);
            _wavByteBuf[o + 2] = (byte)(r & 0xFF);
            _wavByteBuf[o + 3] = (byte)((r >> 8) & 0xFF);
        }
        _wavWriter.Write(_wavByteBuf, 0, bytes);
        _wavFramesWritten += count;
    }

    private void CloseWavRecorder()
    {
        if (_wavWriter is null || _wavStream is null)
            return;
        int dataBytes = _wavFramesWritten * 4;
        _wavWriter.Flush();
        _wavStream.Seek(4, SeekOrigin.Begin);
        _wavWriter.Write(36 + dataBytes);
        _wavStream.Seek(40, SeekOrigin.Begin);
        _wavWriter.Write(dataBytes);
        _wavWriter.Dispose();
        _wavStream.Dispose();
        _wavWriter = null;
        _wavStream = null;
        if (_soundscape is { } ss)
        {
            AudioMixMeter m = ss.Meter;
            GD.Print($"[audio-record] path={_wavPath} frames={_wavFramesWritten} "
                + $"peak={m.MasterPeak:F4} ({m.MasterPeakDbfs:F2} dBFS) "
                + $"rms={m.MasterRmsDbfs:F2} dBFS clipped={m.ClippedSamples} "
                + $"stems(dBFS): eng={m.EngineRmsDbfs:F1} wep={m.WeaponsRmsDbfs:F1} "
                + $"air={m.AirframeRmsDbfs:F1} amb={m.AmbienceRmsDbfs:F1}");
        }
    }

    private void ReportProfile(double[] timings)
    {
        Array.Sort(timings, 0, _profileCount);
        string kind = _soundscape is not null ? "soundscape" : "engine";
        GD.Print($"[engine-audio] kind={kind} voices={_inputs?.Length} fills={_profileCount} "
            + $"samples/fill={(double)_profileFrames / _profileCount:F0} "
            + $"p50-ms={timings[_profileCount / 2]:F3} p95-ms={timings[_profileCount * 95 / 100]:F3}");
        _profileMs = null;
    }

    private static double Fraction(double value) => value - Math.Floor(value);
}
