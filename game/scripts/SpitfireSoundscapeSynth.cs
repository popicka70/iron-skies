using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>Snapshot of read-only flight, camera, mechanism, and damage state for one audio block.</summary>
public readonly record struct SpitfireAudioFrameState(
    double Rpm,
    double Load,
    double ManifoldInHg,
    double SpeedMs,
    double AltitudeM,
    double DensityKgM3,
    double Mach,
    double CriticalMach,
    double LoadFactorG,
    double DynamicPressurePa,
    double BuffetIntensity,
    double EngineDamage,
    double FireIntensity,
    double CoolantC,
    bool Burning,
    bool Feathered,
    bool EngineSeized,
    bool OnGround,
    bool CockpitView,
    double CanopyOpenFraction,
    double GearPosition,
    double FlapPosition,
    double ShiftAltitudeM,
    Vec3 AircraftPos,
    Vec3 AircraftVel,
    Vec3 ListenerPos,
    Vec3 ListenerVel,
    Vec3 ListenerRight,
    double BrakeFraction = 0.0,
    double TailwheelLoadFraction = 0.0,
    bool DiveSirenEnabled = false,
    double DiveBrakeFraction = 0.0,
    double ThermalWear = 0.0,
    double MinOilPressurePsi = 60.0,
    int DeadCylinders = 0,
    double FlutterIntensity = 0.0,
    bool ExtinguisherDischarging = false,
    bool SparCrackTriggered = false,
    bool CableSnapTriggered = false,
    bool DetachmentTriggered = false);

/// <summary>Snapshot of one nearby AI/remote aircraft for exterior flyby Doppler audio.</summary>
public readonly record struct RemoteAircraftAudioState(
    bool Active,
    double Rpm,
    double Load,
    double PropRatio,
    int Blades,
    int Cylinders,
    Vec3 Position,
    Vec3 Velocity);

/// <summary>Running mix metering (peak &amp; RMS per stem and master) — zero allocations.</summary>
public struct AudioMixMeter
{
    public long SampleCount;
    public double MasterPeak;
    public double MasterSumSq;
    public double EngineSumSq;
    public double WeaponsSumSq;
    public double AirframeSumSq;
    public double AmbienceSumSq;
    public int ClippedSamples;

    public void Reset()
    {
        SampleCount = 0;
        MasterPeak = 0.0;
        MasterSumSq = 0.0;
        EngineSumSq = 0.0;
        WeaponsSumSq = 0.0;
        AirframeSumSq = 0.0;
        AmbienceSumSq = 0.0;
        ClippedSamples = 0;
    }

    public readonly double MasterPeakDbfs => LinearToDbfs(MasterPeak);
    public readonly double MasterRmsDbfs => SampleCount > 0 ? LinearToDbfs(Math.Sqrt(MasterSumSq / (2.0 * SampleCount))) : -120.0;
    public readonly double EngineRmsDbfs => SampleCount > 0 ? LinearToDbfs(Math.Sqrt(EngineSumSq / (2.0 * SampleCount))) : -120.0;
    public readonly double WeaponsRmsDbfs => SampleCount > 0 ? LinearToDbfs(Math.Sqrt(WeaponsSumSq / (2.0 * SampleCount))) : -120.0;
    public readonly double AirframeRmsDbfs => SampleCount > 0 ? LinearToDbfs(Math.Sqrt(AirframeSumSq / (2.0 * SampleCount))) : -120.0;
    public readonly double AmbienceRmsDbfs => SampleCount > 0 ? LinearToDbfs(Math.Sqrt(AmbienceSumSq / (2.0 * SampleCount))) : -120.0;

    private static double LinearToDbfs(double amp) =>
        amp > 1e-6 ? 20.0 * Math.Log10(amp) : -120.0;
}

/// <summary>
/// Full procedural 44.1 kHz stereo soundscape synthesiser for the showcase Supermarine
/// Spitfire LF Mk IX (Protected, ADR-0015). Engine-free (no Godot dependency) and strictly
/// allocation-free in <see cref="SetState"/>, <see cref="SetRemoteAircraft"/>, trigger methods,
/// and <see cref="Next"/>.
///
/// <para>Stems mirror <c>game/default_bus_layout.tres</c> (<c>Engine</c>, <c>Weapons</c>,
/// <c>Airframe</c>, <c>Ambience</c> -> <c>Master</c> with soft peak limiting).</para>
/// </summary>
internal sealed partial class SpitfireSoundscapeSynth
{
    public const int Rate = SpitfireAudioMath.SampleRate;
    public const int MaxGunVoices = 16;
    public const int MaxImpactVoices = 8;
    public const int MaxMechImpulses = 8;
    public const int MaxRemoteVoices = 4;

    private const int SineTableSize = 2048;
    private static readonly float[] SineTable = BuildSineTable();
    private static readonly double InvRate = 1.0 / Rate;

    private struct GunVoice
    {
        public bool Active;
        public int SamplesLeft, AgeSamples, CaseDelaySamples;
        public double EndStep, PitchSpanStep, PitchEnv, PitchDecay;
        public double ThumpEnv, ThumpDecay, CrackEnv, CrackDecay, CrackCut;
        public double CaseEnv, CaseDecay, CaseStep1, CaseStep2;
        public double PanL, PanR, ThumpPhase, CrackLp, CrackHp, CasePhase1, CasePhase2;
        public uint Rng;
    }

    private struct ImpactVoice
    {
        public bool Active;
        public int SamplesLeft, AgeSamples;
        public double PanL, PanR, Strength;
        public double P1, P2, P3, P4, F1, F2, F3, F4, E1, E2, E3, E4, D1, D2, D3, D4;
        public uint Rng;
    }

    private struct MechImpulse
    {
        public bool Active;
        public int DelaySamples, SamplesLeft;
        public double LowStep, ClickStep, LowEnv, LowDecay, ClickEnv, ClickDecay;
        public double Amplitude, PanL, PanR, LowPhase, ClickPhase;
        public uint Rng;
    }

    private struct RemoteVoice
    {
        public bool Active, IsJet;
        public double Gain, TargetGain, PanL, PanR, CycleStep, PropStep;
        public double AirLpAlpha, CyclePhase, PropPhase, AirLpState, RoarLpState;
        public uint Rng;
    }

    private readonly EngineSynth _engineSynth;
    private readonly SpitfireAudioMath.FleetSoundscapeProfile _profile;
    private readonly int _engineCount;
    private readonly double[] _enginePans;
    private readonly bool[] _prevEngineSeized;
    private readonly bool[] _prevEngineBurning;
    private bool _engineTrackerInit;

    private readonly GunVoice[] _guns = new GunVoice[MaxGunVoices];
    private readonly ImpactVoice[] _impacts = new ImpactVoice[MaxImpactVoices];
    private readonly MechImpulse[] _mechImpulses = new MechImpulse[MaxMechImpulses];
    private readonly RemoteVoice[] _remotes = new RemoteVoice[MaxRemoteVoices];
    private int _gunCursor;
    private int _impactCursor;
    private int _mechCursor;

    // Sequence states (presentation-only Merlin 66 electric start / shutdown).
    private bool _startupActive;
    private double _startupElapsed;
    private bool _startupSolenoidFired;
    private bool _shutdownActive;
    private double _shutdownElapsed;
    private double _shutdownStartRpm;

    // Mechanism edge-tracking state.
    private bool _mechInitialized;
    private double _prevGearPos;
    private double _prevFlapPos;
    private double _prevCanopyOpen;
    private bool _prevGearMoving;
    private bool _prevFlapMoving;
    private bool _prevCanopyMoving;
    private bool _prevSeized;
    private bool _prevBurning;
    private bool _prevOnGround;
    private double _prevTailwheelLoad;

    // Smoothed block parameters.
    private double _cockpitMix;
    private double _canopyOpen;
    private double _engineLpAlpha;
    private double _engineDryLeak;
    private double _wepMuffleAlpha;
    private double _extAttenuation = 1.0;
    private double _extAirLpAlpha = 1.0;
    private double _extPanL = 0.70710678;
    private double _extPanR = 0.70710678;
    private double _dopplerRatio = 1.0;

    // Engine startup / rough-running DSP states.
    private double _starterMotorGain, _starterMotorStep, _starterPhase;
    private double _boosterBuzzGain, _boosterPhase;
    private double _chugGain, _chugPhase, _chugStep, _coughFactor;
    private double _coastWhineGain, _coastWhineStep, _coastPhase;
    private double _roughSeverity, _misfireEnv = 1.0, _knockEnv, _knockPhase;
    private double _seizureEnv, _seizurePhase;
    private double _panelRattleGain, _panelPhase, _panelLp, _panelBp, _recoilRattleEnv;

    // Engine cockpit & exterior filter states.
    private double _cabinLpL, _cabinLpR, _cabinLp2L, _cabinLp2R, _cabinBodyL, _cabinBodyR;
    private double _extAirLpL, _extAirLpR;

    // Airflow, buffet, g-stress, dive whistle DSP states.
    private double _windClosedGain, _windOpenGain, _windRumbleGain, _windLpAlpha;
    private double _windClosedLp, _windOpenLp, _windOpenHp, _windRumbleLp;
    private double _windGustLfo = 0.8, _windGustTarget = 0.8;
    private int _windGustCounter;
    private double _buffetGain, _buffetPhase, _buffetStep, _buffetLp;
    private double _gStressGain, _gGroanPhase, _gGroanStep, _gCreakEnv, _gCreakPhase;
    private double _diveGain, _divePhase, _diveStep, _diveSvfLow, _diveSvfBand, _diveSvfF;

    // Fleet-only propulsion & ground DSP states (strictly bypassed when _profile.IsSpitfireShowcase == true).
    private double _multiHarmonicGain, _multiHarmonicStep, _multiHarmonicPhase, _multiBeatStep, _multiBeatPhase;
    private double _jetWhineGain, _jetWhineStep, _jetWhinePhase, _jetShaftStep, _jetShaftPhase;
    private double _jetEffluxGain, _jetEffluxLpAlpha, _jetEffluxLp, _jetEffluxLp2, _jetEffluxHp, _jetStallSeverity, _jetStallEnv;
    private double _groundRollGain, _groundRollStep, _groundRollPhase, _groundRollLp;
    private double _brakeSquealGain, _brakeSquealStep, _brakeSquealPhase, _brakeSquealLp;

    // Mechanism continuous DSP states.
    private double _gearPumpGain, _gearPumpStep, _gearPumpPhase, _gearHissLp;
    private double _flapHissGain, _flapValveBurst, _flapHissLp, _flapHissHp;
    private double _canopySlideGain, _canopySlideLp, _canopySlideHp, _canopyRollerPhase;

    // Damage continuous & transient DSP states (glycol, fire, flutter, extinguisher, spar/cable snaps).
    private double _glycolGain, _glycolLp, _glycolHp, _glycolBubblePhase;
    private double _fireGain, _fireRoarLp, _fireCrackleEnv;
    private double _flutterGain, _flutterPhase, _flutterLp, _flutterHp;
    private double _extHissGain, _extValveBurst, _extHissLp, _extHissHp;
    private double _sparCrackEnv, _sparCrackPhase, _sparCrackStep, _sparCrackLp;
    private double _cableSnapEnv, _cableSnapPhase, _cableSnapFreqHz;
    private bool _prevExtDischarging, _prevSparCrack, _prevCableSnap, _prevDetached;

    // Cockpit subtle ambience DSP states.
    private double _radioGain, _radioLp, _radioHp;
    private double _oxygenGain, _oxygenBreathPhase, _oxygenLp, _oxygenHp;

    // Gun cockpit muffling filter states.
    private double _gunMuffleL, _gunMuffleR;
    private double _gunExtAirL, _gunExtAirR;

    private uint _rng = 0x51F17E09u;
    private AudioMixMeter _meter;

    public SpitfireSoundscapeSynth(EngineSoundData?[] data, double[] diameters, double[] pans, double[] ratedRpms,
        bool roarEnabled = true)
        : this(data, diameters, pans, ratedRpms, SpitfireAudioMath.FleetSoundscapeProfile.SpitfireShowcase, roarEnabled)
    {
    }

    public SpitfireSoundscapeSynth(EngineSoundData?[] data, double[] diameters, double[] pans, double[] ratedRpms,
        in SpitfireAudioMath.FleetSoundscapeProfile profile, bool roarEnabled = true)
    {
        _profile = profile;
        _engineCount = Math.Max(1, data.Length);
        _enginePans = new double[_engineCount];
        for (int i = 0; i < _engineCount; i++)
        {
            _enginePans[i] = i < pans.Length ? Math.Clamp(pans[i], -0.85, 0.85) : 0.0;
        }
        _prevEngineSeized = new bool[_engineCount];
        _prevEngineBurning = new bool[_engineCount];

        _engineSynth = new EngineSynth(data, diameters, pans, ratedRpms, roarEnabled);
        for (int i = 0; i < MaxRemoteVoices; i++)
        {
            _remotes[i].Rng = unchecked(0x9E3779B9u + 0x85EBCA77u * (uint)(i + 1));
        }
        _engineLpAlpha = SpitfireAudioMath.OnePoleAlpha(profile.IsSpitfireShowcase ? 650.0 : profile.CockpitCutoffClosedHz);
        _wepMuffleAlpha = SpitfireAudioMath.OnePoleAlpha(1100.0);
        _windLpAlpha = SpitfireAudioMath.OnePoleAlpha(900.0);
        _buffetStep = (profile.IsSpitfireShowcase ? 19.5 : profile.BuffetFreqHz) * InvRate;
        _gGroanStep = 215.0 * (profile.IsSpitfireShowcase ? 1.0 : profile.GCreakFreqScale) * InvRate;
        _diveStep = 1000.0 * InvRate;
        _diveSvfF = 2.0 * Math.Sin(Math.PI * 1000.0 * InvRate);
        _jetEffluxLpAlpha = SpitfireAudioMath.OnePoleAlpha(420.0);
    }

    public SpitfireAudioMath.FleetSoundscapeProfile Profile => _profile;
    public int EngineCount => _engineCount;
    public bool StartupActive => _startupActive;
    public bool ShutdownActive => _shutdownActive;
    public AudioMixMeter Meter => _meter;
    public void ResetMeter() => _meter.Reset();

    /// <summary>Starts the Merlin 66 24V electric starter sequence (presentation only).</summary>
    public void BeginStartupSequence()
    {
        _shutdownActive = false;
        _startupActive = true;
        _startupElapsed = 0.0;
        _startupSolenoidFired = false;
    }

    /// <summary>Starts the engine idle cut-off / fuel-cock shut-down sequence (presentation only).</summary>
    public void BeginShutdownSequence(double initialRpm = 700.0)
    {
        _startupActive = false;
        _shutdownActive = true;
        _shutdownElapsed = 0.0;
        double maxRpm = _profile.IsJet && _profile.JetRatedRpm > 3000.0 ? _profile.JetRatedRpm : 3000.0;
        _shutdownStartRpm = Math.Clamp(initialRpm, 250.0, maxRpm);
        SpawnMechImpulse(delaySec: 0.02, durationSec: 0.14, lowHz: 92.0, clickHz: 340.0, amplitude: 0.24, pan: 0.0);
    }

    public void CancelSequences()
    {
        _startupActive = false;
        _shutdownActive = false;
    }

    /// <summary>Triggers one fixed wing/nose-gun shot synced to <c>WeaponSystem.SlotFiredCount</c>.</summary>
    public void TriggerGunShot(SpitfireAudioMath.GunCalibre calibre, double pan, double strength = 1.0)
    {
        if (!_profile.HasForwardGuns)
        {
            return;
        }

        ref GunVoice v = ref _guns[_gunCursor];
        _gunCursor = (_gunCursor + 1) % MaxGunVoices;
        uint seed = NextUInt(ref _rng);
        double jitter = 0.965 + (seed & 0xFF) / 255.0 * 0.07; // ±3.5% organic pitch spread
        var stereo = SpitfireAudioMath.ConstantPowerPan(pan);
        double gainScale = Math.Clamp(strength, 0.2, 1.5);

        double startHz, endHz, thumpDecaySec, crackDecaySec, durSec;
        double caseHz1 = 5400.0;
        double caseHz2 = 7850.0;
        if (calibre == SpitfireAudioMath.GunCalibre.Cannon30mm)
        {
            // 30 mm MK 108 heavy low-frequency blast & deep mechanical bolt thump.
            startHz = 112.0 * jitter;
            endHz = 36.0 * jitter;
            thumpDecaySec = 0.044;
            crackDecaySec = 0.038;
            durSec = 0.165;
            v.CrackCut = 0.24;
            v.ThumpEnv = 0.68;
            v.CrackEnv = 0.56;
            caseHz1 = 3400.0;
            caseHz2 = 5100.0;
        }
        else if (calibre == SpitfireAudioMath.GunCalibre.Hispano20mm)
        {
            startHz = 165.0 * jitter;
            endHz = 56.0 * jitter;
            thumpDecaySec = 0.026;
            crackDecaySec = 0.028;
            durSec = 0.115;
            v.CrackCut = 0.36;
            v.ThumpEnv = 0.52;
            v.CrackEnv = 0.62;
        }
        else if (calibre == SpitfireAudioMath.GunCalibre.Browning50)
        {
            startHz = 235.0 * jitter;
            endHz = 95.0 * jitter;
            thumpDecaySec = 0.015;
            crackDecaySec = 0.016;
            durSec = 0.068;
            v.CrackCut = 0.52;
            v.ThumpEnv = 0.34;
            v.CrackEnv = 0.44;
        }
        else
        {
            startHz = 310.0 * jitter;
            endHz = 135.0 * jitter;
            thumpDecaySec = 0.011;
            crackDecaySec = 0.012;
            durSec = 0.052;
            v.CrackCut = 0.64;
            v.ThumpEnv = 0.24;
            v.CrackEnv = 0.34;
        }

        v.Active = true;
        v.SamplesLeft = (int)(durSec * Rate);
        v.AgeSamples = 0;
        v.CaseDelaySamples = (int)((0.032 + ((seed >> 8) & 0x3F) / 63.0 * 0.028) * Rate);
        v.EndStep = endHz * InvRate;
        v.PitchSpanStep = (startHz - endHz) * InvRate;
        v.PitchEnv = 1.0;
        v.PitchDecay = Math.Exp(-InvRate / 0.012);
        v.ThumpDecay = Math.Exp(-InvRate / thumpDecaySec);
        v.CrackDecay = Math.Exp(-InvRate / crackDecaySec);
        v.CaseEnv = 0.032;
        v.CaseDecay = Math.Exp(-InvRate / 0.014);
        v.CaseStep1 = caseHz1 * jitter * InvRate;
        v.CaseStep2 = caseHz2 * jitter * InvRate;
        v.PanL = stereo.Left * gainScale;
        v.PanR = stereo.Right * gainScale;
        v.ThumpPhase = 0.0;
        v.CrackLp = 0.0;
        v.CrackHp = 0.0;
        v.CasePhase1 = 0.0;
        v.CasePhase2 = 0.0;
        v.Rng = seed | 1u;

        double recoilBoost = calibre == SpitfireAudioMath.GunCalibre.Cannon30mm
            ? 0.42
            : calibre == SpitfireAudioMath.GunCalibre.Hispano20mm
                ? 0.28
                : 0.14;
        _recoilRattleEnv = Math.Min(1.0, _recoilRattleEnv + recoilBoost);
    }

    /// <summary>Triggers a metallic airframe impact clang at lateral body offset <paramref name="bodyY"/>.</summary>
    public void TriggerAirframeHit(double bodyY, double strength = 1.0)
    {
        ref ImpactVoice v = ref _impacts[_impactCursor];
        _impactCursor = (_impactCursor + 1) % MaxImpactVoices;
        uint seed = NextUInt(ref _rng);
        double pan = Math.Clamp(bodyY / 2.2, -0.85, 0.85);
        var stereo = SpitfireAudioMath.ConstantPowerPan(pan);
        double spread = 0.92 + (seed & 0xFF) / 255.0 * 0.18;
        v.Active = true;
        v.SamplesLeft = (int)(0.22 * Rate);
        v.AgeSamples = 0;
        v.PanL = stereo.Left;
        v.PanR = stereo.Right;
        v.Strength = Math.Clamp(strength, 0.35, 1.5) * 0.62;
        v.P1 = v.P2 = v.P3 = v.P4 = 0.0;
        v.F1 = 385.0 * spread * InvRate;
        v.F2 = 880.0 * spread * InvRate;
        v.F3 = 1710.0 * spread * InvRate;
        v.F4 = 3140.0 * spread * InvRate;
        v.E1 = 0.36;
        v.E2 = 0.30;
        v.E3 = 0.22;
        v.E4 = 0.16;
        v.D1 = Math.Exp(-InvRate / 0.055);
        v.D2 = Math.Exp(-InvRate / 0.040);
        v.D3 = Math.Exp(-InvRate / 0.025);
        v.D4 = Math.Exp(-InvRate / 0.014);
        v.Rng = seed | 1u;
        _recoilRattleEnv = Math.Min(1.0, _recoilRattleEnv + 0.45);
    }

    /// <summary>Updates one nearby AI/remote aircraft slot [0..MaxRemoteVoices-1] (zero allocations).</summary>
    public void SetRemoteAircraft(int slot, in RemoteAircraftAudioState remote, in SpitfireAudioFrameState listener, double dt)
    {
        if ((uint)slot >= MaxRemoteVoices)
        {
            return;
        }
        ref RemoteVoice v = ref _remotes[slot];
        if (!remote.Active || remote.Rpm < 150.0)
        {
            v.TargetGain = 0.0;
            v.Active = v.Gain > 1e-4;
            return;
        }

        double dist = (remote.Position - listener.ListenerPos).Length;
        double atten = SpitfireAudioMath.ComputeDistanceAttenuation(dist, refDistanceM: 18.0, maxDistanceM: 1600.0);
        if (atten <= 1e-4)
        {
            v.TargetGain = 0.0;
            v.Active = v.Gain > 1e-4;
            return;
        }

        double c = SpitfireAudioMath.SpeedOfSoundMs(listener.AltitudeM);
        double doppler = SpitfireAudioMath.ComputeDopplerRatio(
            remote.Position, remote.Velocity, listener.ListenerPos, listener.ListenerVel, c);
        var stereo = SpitfireAudioMath.ComputeStereoPan(
            remote.Position, listener.ListenerPos, listener.ListenerRight, out _);

        double cockpitScale = listener.CockpitView ? (0.28 + 0.52 * listener.CanopyOpenFraction) : 1.0;
        v.Active = true;
        v.IsJet = remote.Blades <= 0 || remote.Cylinders <= 0;
        v.TargetGain = atten * cockpitScale * (0.35 + 0.65 * Math.Clamp(remote.Load, 0.0, 1.0)) * 0.48;
        v.PanL = stereo.Left;
        v.PanR = stereo.Right;
        if (v.IsJet)
        {
            double whineHz = Math.Clamp((remote.Rpm / 60.0) * 16.0 * doppler, 320.0, 6200.0);
            double shaftHz = Math.Clamp((remote.Rpm / 60.0) * doppler, 25.0, 300.0);
            v.CycleStep = Math.Clamp(whineHz * InvRate, 0.0005, 0.42);
            v.PropStep = Math.Clamp(shaftHz * InvRate, 0.0002, 0.20);
        }
        else
        {
            double cyl = Math.Clamp(remote.Cylinders, 6, 24);
            double firingHz = EngineSynth.FiringHz(remote.Rpm, (int)cyl) * doppler;
            double propHz = EngineSynth.PropHz(remote.Rpm, remote.PropRatio > 0 ? remote.PropRatio : 0.477,
                Math.Clamp(remote.Blades, 2, 5)) * doppler;
            v.CycleStep = Math.Clamp(firingHz * InvRate, 0.0002, 0.42);
            v.PropStep = Math.Clamp(propHz * InvRate, 0.0002, 0.42);
        }
        double airHz = SpitfireAudioMath.ComputeAirAbsorptionCutoffHz(dist);
        if (listener.CockpitView)
        {
            airHz = Math.Min(airHz, 950.0 + 1800.0 * listener.CanopyOpenFraction);
        }
        v.AirLpAlpha = SpitfireAudioMath.OnePoleAlpha(airHz);

        double smooth = 1.0 - Math.Exp(-14.0 * Math.Max(0.001, dt));
        v.Gain += (v.TargetGain - v.Gain) * smooth;
    }

    public void ClearRemoteAircraftFrom(int startSlot)
    {
        for (int i = Math.Max(0, startSlot); i < MaxRemoteVoices; i++)
        {
            _remotes[i].TargetGain = 0.0;
            _remotes[i].Gain *= 0.85;
            if (_remotes[i].Gain < 1e-4)
            {
                _remotes[i].Gain = 0.0;
                _remotes[i].Active = false;
            }
        }
    }

    /// <summary>
    /// Updates all synthesis parameters for multi-engine or single-engine fleet aircraft (zero allocations).
    /// Delegates <c>spitfire-mk9</c> verbatim to <see cref="SetState(in SpitfireAudioFrameState, double)"/>.
    /// </summary>
    public void SetState(in SpitfireAudioFrameState s, ReadOnlySpan<EngineSoundInput> engines, double dt)
    {
        if (_profile.IsSpitfireShowcase)
        {
            SetState(s, dt);
            return;
        }
        SetStateFleet(s, engines, dt);
    }

    /// <summary>Updates all synthesis parameters from read-only flight/camera state (zero allocations).</summary>
    public void SetState(in SpitfireAudioFrameState s, double dt)
    {
        if (!_profile.IsSpitfireShowcase)
        {
            SetStateFleet(s, ReadOnlySpan<EngineSoundInput>.Empty, dt);
            return;
        }

        double clampedDt = double.IsFinite(dt) && dt > 0.0 ? Math.Min(dt, 0.1) : 1.0 / 60.0;
        double smooth = 1.0 - Math.Exp(-18.0 * clampedDt);

        double canopyOpen = Math.Clamp(s.CanopyOpenFraction, 0.0, 1.0);
        _canopyOpen += (canopyOpen - _canopyOpen) * smooth;
        _cockpitMix += ((s.CockpitView ? 1.0 : 0.0) - _cockpitMix) * smooth;

        double c = SpitfireAudioMath.SpeedOfSoundMs(s.AltitudeM);
        double targetDoppler = 1.0;
        double targetAtten = 1.0;
        double targetAirHz = 18_000.0;
        double targetPanL = 0.70710678;
        double targetPanR = 0.70710678;

        if (!s.CockpitView)
        {
            double dist = (s.AircraftPos - s.ListenerPos).Length;
            targetDoppler = SpitfireAudioMath.ComputeDopplerRatio(
                s.AircraftPos, s.AircraftVel, s.ListenerPos, s.ListenerVel, c);
            targetAtten = SpitfireAudioMath.ComputeDistanceAttenuation(dist);
            targetAirHz = SpitfireAudioMath.ComputeAirAbsorptionCutoffHz(dist);
            if (dist > 3.0)
            {
                var stereo = SpitfireAudioMath.ComputeStereoPan(
                    s.AircraftPos, s.ListenerPos, s.ListenerRight, out _);
                targetPanL = stereo.Left;
                targetPanR = stereo.Right;
            }
        }
        _dopplerRatio += (targetDoppler - _dopplerRatio) * smooth;
        _extAttenuation += (targetAtten - _extAttenuation) * smooth;
        _extAirLpAlpha = SpitfireAudioMath.OnePoleAlpha(targetAirHz);
        _extPanL += (targetPanL - _extPanL) * smooth;
        _extPanR += (targetPanR - _extPanR) * smooth;

        double rpm = s.Rpm;
        double load = s.Load;
        double map = s.ManifoldInHg;
        bool burning = s.Burning;
        _starterMotorGain = 0.0;
        _boosterBuzzGain = 0.0;
        _chugGain = 0.0;
        _coughFactor = 0.0;
        _coastWhineGain = 0.0;

        if (_startupActive)
        {
            _startupElapsed += clampedDt;
            var env = SpitfireAudioMath.EvaluateStartupPhase(_startupElapsed);
            rpm = env.EffectiveRpm;
            load = env.Load;
            burning = env.Burning;
            map = env.Burning ? 14.0 + env.Load * 24.0 : 12.0;
            _boosterBuzzGain = env.BoosterBuzzGain * (s.CockpitView ? 0.14 : 0.05);
            _starterMotorGain = env.StarterMotorGain * (s.CockpitView ? 0.18 : 0.14);
            _starterMotorStep = env.StarterMotorHz * _dopplerRatio * InvRate;
            _chugGain = env.CompressionChugGain * 0.24;
            _chugStep = Math.Max(1.8, env.EffectiveRpm / 60.0 * 3.0) * InvRate;
            _coughFactor = env.CoughFactor;
            if (!_startupSolenoidFired && env.SolenoidClickTrigger > 0.5)
            {
                _startupSolenoidFired = true;
                SpawnMechImpulse(0.0, 0.055, lowHz: 210.0, clickHz: 2100.0, amplitude: 0.28, pan: -0.25);
            }
            if (_startupElapsed >= SpitfireAudioMath.StartupSequenceDurationSec)
            {
                _startupActive = false;
            }
        }
        else if (_shutdownActive)
        {
            _shutdownElapsed += clampedDt;
            var env = SpitfireAudioMath.EvaluateShutdownPhase(_shutdownElapsed, _shutdownStartRpm);
            rpm = env.EffectiveRpm;
            load = 0.0;
            map = 10.0;
            burning = false;
            _coastWhineGain = env.CoastWhineGain * 0.11;
            _coastWhineStep = env.CoastWhineHz * _dopplerRatio * InvRate;
            _chugGain = env.CompressionStopGain * 0.16;
            _chugStep = Math.Max(1.2, env.EffectiveRpm / 60.0 * 2.5) * InvRate;
            if (_shutdownElapsed >= SpitfireAudioMath.ShutdownSequenceDurationSec)
            {
                _shutdownActive = false;
            }
        }

        _engineSynth.SetEnvironment(0.0, cockpit: false, clampedDt);
        _engineSynth.SetEngine(0,
            new EngineSoundInput(rpm, load, s.EngineDamage, burning, s.Feathered, s.ShiftAltitudeM, map, _dopplerRatio),
            s.SpeedMs, s.AltitudeM, clampedDt);

        var cockpitAcoustics = SpitfireAudioMath.ComputeCockpitFilterParams(s.CockpitView, _canopyOpen);
        _engineLpAlpha = SpitfireAudioMath.OnePoleAlpha(cockpitAcoustics.LowPassCutoffHz);
        _engineDryLeak = cockpitAcoustics.DryLeakage;
        _wepMuffleAlpha = SpitfireAudioMath.OnePoleAlpha(1100.0 + _canopyOpen * 3200.0);

        double idleShake = rpm > 250.0 ? Math.Clamp(1.0 - (rpm - 650.0) / 850.0, 0.0, 1.0) * 0.55 : 0.0;
        double groundRoll = s.OnGround ? Math.Clamp(s.SpeedMs / 40.0, 0.0, 1.0) * 0.50 : 0.0;
        double targetRattle = cockpitAcoustics.PanelRattleBaseGain
            * (0.30 + idleShake + 0.55 * load + groundRoll + 1.15 * s.BuffetIntensity + 1.40 * _recoilRattleEnv);
        _panelRattleGain += (targetRattle - _panelRattleGain) * smooth;

        var wind = SpitfireAudioMath.ComputeWindProfile(s.SpeedMs, s.DensityKgM3, _canopyOpen, s.CockpitView);
        double windExtScale = s.CockpitView ? 1.0 : _extAttenuation * 0.45;
        _windClosedGain += (wind.ClosedBoundaryGain * windExtScale - _windClosedGain) * smooth;
        _windOpenGain += (wind.OpenTurbulenceGain * windExtScale - _windOpenGain) * smooth;
        _windRumbleGain += (wind.LowRumbleGain * windExtScale - _windRumbleGain) * smooth;
        _windLpAlpha = SpitfireAudioMath.OnePoleAlpha(s.CockpitView ? wind.HighHissCutoffHz : Math.Min(wind.HighHissCutoffHz, targetAirHz));

        double targetBuffet = SpitfireAudioMath.ComputeStallBuffetGain(s.BuffetIntensity, s.SpeedMs, s.OnGround);
        _buffetGain += (targetBuffet - _buffetGain) * smooth;

        double targetGStress = SpitfireAudioMath.ComputeGStressGain(s.LoadFactorG, s.DynamicPressurePa, s.OnGround);
        _gStressGain += (targetGStress - _gStressGain) * smooth;
        _gGroanStep = (215.0 + 95.0 * _gStressGain) * InvRate;

        var dive = SpitfireAudioMath.ComputeDiveWhistle(s.SpeedMs, s.Mach, s.CriticalMach, s.OnGround);
        double diveAtten = s.CockpitView ? (0.45 + 0.55 * _canopyOpen) : _extAttenuation;
        _diveGain += (dive.Gain * 0.14 * diveAtten - _diveGain) * smooth;
        double diveHz = Math.Clamp(dive.FrequencyHz * _dopplerRatio, 300.0, 4500.0);
        _diveStep = diveHz * InvRate;
        _diveSvfF = 2.0 * Math.Sin(Math.PI * _diveStep);
        UpdateDiveSiren(s, smooth);

        UpdateMechanisms(s, clampedDt, smooth);

        double glycolTarget = SpitfireAudioMath.ComputeGlycolHissGain(s.EngineDamage, s.CoolantC)
            * (s.CockpitView ? (0.14 + 0.20 * _canopyOpen) : 0.28 * _extAttenuation);
        _glycolGain += (glycolTarget - _glycolGain) * smooth;
        _roughSeverity = ComputeCombinedRoughness(
            s.EngineDamage, s.ThermalWear, s.MinOilPressurePsi, s.DeadCylinders, burning);
        UpdateDamageAudioCues(s, smooth);

        if (_mechInitialized)
        {
            if (!_prevSeized && s.EngineSeized)
            {
                _seizureEnv = 1.0;
                SpawnMechImpulse(0.0, 0.24, lowHz: 75.0, clickHz: 1150.0, amplitude: 0.45, pan: 0.0);
            }
            if (_prevBurning && !burning && !_shutdownActive && !_startupActive && rpm > 400.0)
            {
                SpawnMechImpulse(0.0, 0.14, lowHz: 96.0, clickHz: 320.0, amplitude: 0.22, pan: 0.0);
            }
        }
        _prevSeized = s.EngineSeized;
        _prevBurning = burning;

        double targetRadio = s.CockpitView ? 0.0055 : 0.0;
        double targetOxygen = s.CockpitView && s.AltitudeM > 3000.0
            ? Math.Clamp((s.AltitudeM - 3000.0) / 3000.0, 0.0, 1.0) * 0.012
            : 0.0;
        _radioGain += (targetRadio - _radioGain) * smooth;
        _oxygenGain += (targetOxygen - _oxygenGain) * smooth;
    }

    private void SetStateFleet(in SpitfireAudioFrameState s, ReadOnlySpan<EngineSoundInput> engines, double dt)
    {
        double clampedDt = double.IsFinite(dt) && dt > 0.0 ? Math.Min(dt, 0.1) : 1.0 / 60.0;
        double smooth = 1.0 - Math.Exp(-18.0 * clampedDt);

        double canopyOpen = Math.Clamp(s.CanopyOpenFraction, 0.0, 1.0);
        _canopyOpen += (canopyOpen - _canopyOpen) * smooth;
        _cockpitMix += ((s.CockpitView ? 1.0 : 0.0) - _cockpitMix) * smooth;

        double c = SpitfireAudioMath.SpeedOfSoundMs(s.AltitudeM);
        double targetDoppler = 1.0;
        double targetAtten = 1.0;
        double targetAirHz = 18_000.0;
        double targetPanL = 0.70710678;
        double targetPanR = 0.70710678;

        if (!s.CockpitView)
        {
            double dist = (s.AircraftPos - s.ListenerPos).Length;
            targetDoppler = SpitfireAudioMath.ComputeDopplerRatio(
                s.AircraftPos, s.AircraftVel, s.ListenerPos, s.ListenerVel, c);
            targetAtten = SpitfireAudioMath.ComputeDistanceAttenuation(dist);
            targetAirHz = SpitfireAudioMath.ComputeAirAbsorptionCutoffHz(dist);
            if (dist > 3.0)
            {
                var stereo = SpitfireAudioMath.ComputeStereoPan(
                    s.AircraftPos, s.ListenerPos, s.ListenerRight, out _);
                targetPanL = stereo.Left;
                targetPanR = stereo.Right;
            }
        }
        _dopplerRatio += (targetDoppler - _dopplerRatio) * smooth;
        _extAttenuation += (targetAtten - _extAttenuation) * smooth;
        _extAirLpAlpha = SpitfireAudioMath.OnePoleAlpha(targetAirHz);
        _extPanL += (targetPanL - _extPanL) * smooth;
        _extPanR += (targetPanR - _extPanR) * smooth;

        bool overrideSeq = false;
        double seqRpm = s.Rpm;
        double seqLoad = s.Load;
        double seqMap = s.ManifoldInHg;
        bool seqBurning = s.Burning;
        _starterMotorGain = 0.0;
        _boosterBuzzGain = 0.0;
        _chugGain = 0.0;
        _coughFactor = 0.0;
        _coastWhineGain = 0.0;

        if (_startupActive)
        {
            overrideSeq = true;
            _startupElapsed += clampedDt;
            var env = _profile.IsJet
                ? SpitfireAudioMath.EvaluateJetStartupPhase(_startupElapsed, _profile.JetRatedRpm)
                : SpitfireAudioMath.EvaluateStartupPhase(_startupElapsed);
            seqRpm = env.EffectiveRpm;
            seqLoad = env.Load;
            seqBurning = env.Burning;
            seqMap = env.Burning ? 14.0 + env.Load * 24.0 : 12.0;
            _boosterBuzzGain = env.BoosterBuzzGain * (s.CockpitView ? 0.14 : 0.05);
            _starterMotorGain = env.StarterMotorGain * (s.CockpitView ? 0.18 : 0.14);
            _starterMotorStep = env.StarterMotorHz * _dopplerRatio * InvRate;
            _chugGain = _profile.IsJet ? 0.0 : env.CompressionChugGain * 0.24;
            _chugStep = Math.Max(1.8, env.EffectiveRpm / 60.0 * 3.0) * InvRate;
            _coughFactor = _profile.IsJet ? 0.0 : env.CoughFactor;
            if (!_startupSolenoidFired && env.SolenoidClickTrigger > 0.5)
            {
                _startupSolenoidFired = true;
                SpawnMechImpulse(0.0, 0.055, lowHz: 210.0, clickHz: 2100.0, amplitude: 0.28, pan: -0.25);
            }
            if (_startupElapsed >= SpitfireAudioMath.StartupSequenceDurationSec)
            {
                _startupActive = false;
            }
        }
        else if (_shutdownActive)
        {
            overrideSeq = true;
            _shutdownElapsed += clampedDt;
            var env = _profile.IsJet
                ? SpitfireAudioMath.EvaluateJetShutdownPhase(_shutdownElapsed, _shutdownStartRpm, _profile.JetRatedRpm)
                : SpitfireAudioMath.EvaluateShutdownPhase(_shutdownElapsed, _shutdownStartRpm);
            seqRpm = env.EffectiveRpm;
            seqLoad = 0.0;
            seqMap = 10.0;
            seqBurning = false;
            _coastWhineGain = env.CoastWhineGain * (_profile.IsJet ? 0.14 : 0.11);
            _coastWhineStep = env.CoastWhineHz * _dopplerRatio * InvRate;
            _chugGain = _profile.IsJet ? 0.0 : env.CompressionStopGain * 0.16;
            _chugStep = Math.Max(1.2, env.EffectiveRpm / 60.0 * 2.5) * InvRate;
            if (_shutdownElapsed >= SpitfireAudioMath.ShutdownSequenceDurationSec)
            {
                _shutdownActive = false;
            }
        }

        _engineSynth.SetEnvironment(0.0, cockpit: false, clampedDt);

        double rpmSum = 0.0;
        double loadSum = 0.0;
        double minRunningRpm = double.MaxValue;
        double maxRunningRpm = 0.0;
        int runningCount = 0;
        double maxDamage = s.EngineDamage;
        double maxBurningDamage = 0.0;
        bool anyBurning = false;

        for (int i = 0; i < _engineCount; i++)
        {
            EngineSoundInput ei;
            bool unitSeized;
            if (overrideSeq)
            {
                ei = new EngineSoundInput(seqRpm, seqLoad, s.EngineDamage, seqBurning, s.Feathered, s.ShiftAltitudeM, seqMap, _dopplerRatio);
                unitSeized = s.EngineSeized;
            }
            else if (i < engines.Length)
            {
                EngineSoundInput src = engines[i];
                ei = src with { DopplerRatio = _dopplerRatio };
                unitSeized = src.Damage >= 0.98 || (s.EngineSeized && _engineCount == 1);
            }
            else
            {
                ei = new EngineSoundInput(s.Rpm, s.Load, s.EngineDamage, s.Burning, s.Feathered, s.ShiftAltitudeM, s.ManifoldInHg, _dopplerRatio);
                unitSeized = s.EngineSeized;
            }

            _engineSynth.SetEngine(i, ei, s.SpeedMs, s.AltitudeM, clampedDt);

            double unitRpm = double.IsFinite(ei.Rpm) ? Math.Max(0.0, ei.Rpm) : 0.0;
            double unitLoad = double.IsFinite(ei.Load) ? Math.Clamp(ei.Load, 0.0, 1.0) : 0.0;
            rpmSum += unitRpm;
            loadSum += unitLoad;
            if (ei.Damage > maxDamage) maxDamage = ei.Damage;
            if (ei.Burning)
            {
                anyBurning = true;
                if (ei.Damage > maxBurningDamage) maxBurningDamage = ei.Damage;
            }
            if (unitRpm > 120.0)
            {
                runningCount++;
                if (unitRpm < minRunningRpm) minRunningRpm = unitRpm;
                if (unitRpm > maxRunningRpm) maxRunningRpm = unitRpm;
            }

            if (_engineTrackerInit)
            {
                double pan = _enginePans[i];
                if (!_prevEngineSeized[i] && unitSeized)
                {
                    _seizureEnv = 1.0;
                    SpawnMechImpulse(0.0, 0.24, lowHz: _profile.IsJet ? 115.0 : 75.0,
                        clickHz: _profile.IsJet ? 1850.0 : 1150.0, amplitude: 0.45, pan: pan);
                }
                if (_prevEngineBurning[i] && !ei.Burning && !_shutdownActive && !_startupActive && unitRpm > 400.0)
                {
                    SpawnMechImpulse(0.0, 0.14, lowHz: _profile.IsJet ? 130.0 : 96.0,
                        clickHz: _profile.IsJet ? 680.0 : 320.0, amplitude: 0.22, pan: pan);
                }
            }
            _prevEngineSeized[i] = unitSeized;
            _prevEngineBurning[i] = ei.Burning;
        }
        _engineTrackerInit = true;

        double avgRpm = rpmSum / _engineCount;
        double avgLoad = loadSum / _engineCount;

        // Axial turbojet (Jumo 004B) vs multi-engine piston harmonic layers.
        if (_profile.IsJet)
        {
            var jet = SpitfireAudioMath.ComputeJetAcousticParams(
                avgRpm, avgLoad, anyBurning, maxBurningDamage, _dopplerRatio, _profile);
            _jetWhineGain += (jet.CompressorWhineGain - _jetWhineGain) * smooth;
            _jetWhineStep = jet.CompressorWhineHz * InvRate;
            _jetShaftStep = Math.Clamp((avgRpm / 60.0) * _dopplerRatio, 5.0, 300.0) * InvRate;
            _jetEffluxGain += (jet.EffluxRoarGain - _jetEffluxGain) * smooth;
            _jetEffluxLpAlpha = SpitfireAudioMath.OnePoleAlpha(jet.EffluxCutoffHz);
            double wearSurge = s.ThermalWear > 0.20 ? Math.Clamp((s.ThermalWear - 0.20) / 0.70, 0.0, 0.85) : 0.0;
            _jetStallSeverity = Math.Max(jet.CompressorStallSeverity, anyBurning ? wearSurge : 0.0);
            _multiHarmonicGain = 0.0;
            _roughSeverity = 0.0; // Piston cylinder misfire/knock suppressed on axial turbojets
        }
        else
        {
            _jetWhineGain = 0.0;
            _jetEffluxGain = 0.0;
            _jetStallSeverity = 0.0;
            _roughSeverity = ComputeCombinedRoughness(
                maxBurningDamage, s.ThermalWear, s.MinOilPressurePsi, s.DeadCylinders, anyBurning);

            if (_engineCount > 1 && runningCount >= 1 && _profile.MultiEngineHarmonicScale > 0.0)
            {
                double runningFrac = runningCount / (double)_engineCount;
                double targetHarm = _profile.MultiEngineHarmonicScale * runningFrac * (0.45 + 0.55 * avgLoad);
                _multiHarmonicGain += (targetHarm - _multiHarmonicGain) * smooth;
                double fundHz = Math.Clamp((avgRpm / 60.0) * 1.5 * _dopplerRatio, 24.0, 120.0);
                double beatHz = runningCount >= 2
                    ? Math.Clamp(1.6 + Math.Abs(maxRunningRpm - minRunningRpm) * 0.04, 1.4, 7.5)
                    : 1.5;
                _multiHarmonicStep = fundHz * InvRate;
                _multiBeatStep = beatHz * InvRate;
            }
            else
            {
                _multiHarmonicGain += (0.0 - _multiHarmonicGain) * smooth;
            }
        }

        var cockpitAcoustics = SpitfireAudioMath.ComputeCockpitFilterParams(s.CockpitView, _canopyOpen, _profile);
        _engineLpAlpha = SpitfireAudioMath.OnePoleAlpha(cockpitAcoustics.LowPassCutoffHz);
        _engineDryLeak = cockpitAcoustics.DryLeakage;
        _wepMuffleAlpha = SpitfireAudioMath.OnePoleAlpha(1100.0 + _canopyOpen * 3200.0);

        double idleShake = !_profile.IsJet && avgRpm > 250.0
            ? Math.Clamp(1.0 - (avgRpm - 650.0) / 850.0, 0.0, 1.0) * 0.55
            : 0.0;
        double groundRollRattle = s.OnGround ? Math.Clamp(s.SpeedMs / 40.0, 0.0, 1.0) * 0.50 * _profile.GroundRollScale : 0.0;
        double targetRattle = cockpitAcoustics.PanelRattleBaseGain
            * (0.30 + idleShake + 0.55 * avgLoad + groundRollRattle + 1.15 * s.BuffetIntensity + 1.40 * _recoilRattleEnv);
        _panelRattleGain += (targetRattle - _panelRattleGain) * smooth;

        var wind = SpitfireAudioMath.ComputeWindProfile(s.SpeedMs, s.DensityKgM3, _canopyOpen, s.CockpitView, _profile);
        double windExtScale = s.CockpitView ? 1.0 : _extAttenuation * 0.45;
        _windClosedGain += (wind.ClosedBoundaryGain * windExtScale - _windClosedGain) * smooth;
        _windOpenGain += (wind.OpenTurbulenceGain * windExtScale - _windOpenGain) * smooth;
        _windRumbleGain += (wind.LowRumbleGain * windExtScale - _windRumbleGain) * smooth;
        _windLpAlpha = SpitfireAudioMath.OnePoleAlpha(s.CockpitView ? wind.HighHissCutoffHz : Math.Min(wind.HighHissCutoffHz, targetAirHz));

        double targetBuffet = SpitfireAudioMath.ComputeStallBuffetGain(s.BuffetIntensity, s.SpeedMs, s.OnGround);
        _buffetGain += (targetBuffet - _buffetGain) * smooth;
        _buffetStep = _profile.BuffetFreqHz * InvRate;

        double targetGStress = SpitfireAudioMath.ComputeGStressGain(s.LoadFactorG, s.DynamicPressurePa, s.OnGround, _profile);
        _gStressGain += (targetGStress - _gStressGain) * smooth;
        _gGroanStep = (215.0 + 95.0 * _gStressGain) * _profile.GCreakFreqScale * InvRate;

        var dive = SpitfireAudioMath.ComputeDiveWhistle(s.SpeedMs, s.Mach, s.CriticalMach, s.OnGround, _profile);
        double diveAtten = s.CockpitView ? (0.45 + 0.55 * _canopyOpen) : _extAttenuation;
        _diveGain += (dive.Gain * 0.14 * diveAtten - _diveGain) * smooth;
        double diveHz = Math.Clamp(dive.FrequencyHz * _dopplerRatio, 300.0, 4500.0);
        _diveStep = diveHz * InvRate;
        _diveSvfF = 2.0 * Math.Sin(Math.PI * _diveStep);
        UpdateDiveSiren(s, smooth);

        UpdateMechanisms(s, clampedDt, smooth);

        double glycolTarget = _profile.HasLiquidCoolant
            ? SpitfireAudioMath.ComputeGlycolHissGain(maxDamage, s.CoolantC)
                * (s.CockpitView ? (0.14 + 0.20 * _canopyOpen) : 0.28 * _extAttenuation)
            : 0.0;
        _glycolGain += (glycolTarget - _glycolGain) * smooth;
        UpdateDamageAudioCues(s, smooth);
        if (_mechInitialized && !_prevSeized && s.EngineSeized && _seizureEnv < 0.5)
        {
            _seizureEnv = 1.0;
            SpawnMechImpulse(0.0, 0.24, lowHz: _profile.IsJet ? 115.0 : 75.0,
                clickHz: _profile.IsJet ? 1850.0 : 1150.0, amplitude: 0.45, pan: 0.0);
        }

        _prevSeized = s.EngineSeized;
        _prevBurning = anyBurning;

        double targetRadio = s.CockpitView ? 0.0055 : 0.0;
        double targetOxygen = s.CockpitView && s.AltitudeM > 3000.0
            ? Math.Clamp((s.AltitudeM - 3000.0) / 3000.0, 0.0, 1.0) * 0.012
            : 0.0;
        _radioGain += (targetRadio - _radioGain) * smooth;
        _oxygenGain += (targetOxygen - _oxygenGain) * smooth;
    }

    private void UpdateMechanisms(in SpitfireAudioFrameState s, double dt, double smooth)
    {
        if (!_mechInitialized)
        {
            _mechInitialized = true;
            _prevGearPos = s.GearPosition;
            _prevFlapPos = s.FlapPosition;
            _prevCanopyOpen = s.CanopyOpenFraction;
            _prevGearMoving = false;
            _prevFlapMoving = false;
            _prevCanopyMoving = false;
            _prevOnGround = s.OnGround;
            _prevTailwheelLoad = s.TailwheelLoadFraction;
            return;
        }

        double invDt = dt > 1e-4 ? 1.0 / dt : 60.0;
        double dGear = (s.GearPosition - _prevGearPos) * invDt;
        double dFlap = (s.FlapPosition - _prevFlapPos) * invDt;
        double dCanopy = (s.CanopyOpenFraction - _prevCanopyOpen) * invDt;

        bool gearMoving = _profile.HasRetractableGear && Math.Abs(dGear) > 0.004;
        bool flapMoving = Math.Abs(dFlap) > 0.004;
        bool canopyMoving = Math.Abs(dCanopy) > 0.015;
        double mechScale = s.CockpitView ? 1.0 : 0.72 * _extAttenuation;

        if (_profile.HasRetractableGear)
        {
            if (gearMoving && !_prevGearMoving)
            {
                SpawnMechImpulse(0.0, 0.06, lowHz: 185.0, clickHz: 1650.0, amplitude: 0.24 * mechScale, pan: 0.35);
            }
            bool lockedDown = _prevGearPos < 0.99 && s.GearPosition >= 0.99;
            bool lockedUp = _prevGearPos > 0.01 && s.GearPosition <= 0.01;
            if (lockedDown || lockedUp)
            {
                double lockAmp = (lockedDown ? 0.52 : 0.44) * mechScale;
                SpawnMechImpulse(0.000, 0.20, lowHz: 68.0, clickHz: 980.0, amplitude: lockAmp, pan: -0.32);
                SpawnMechImpulse(0.085, 0.22, lowHz: 62.0, clickHz: 890.0, amplitude: lockAmp * 0.92, pan: +0.32);
            }

            double targetGearGain = gearMoving ? 0.16 * mechScale : 0.0;
            double gearPitchHz = dGear < 0.0 ? 415.0 : 335.0;
            _gearPumpGain += (targetGearGain - _gearPumpGain) * smooth;
            _gearPumpStep = gearPitchHz * _dopplerRatio * InvRate;
        }
        else
        {
            // Fixed undercarriage (e.g. Ju 52/3m): strictly suppress retractable hydraulic pump whine and uplocks.
            _gearPumpGain = 0.0;
        }

        if (!_profile.IsSpitfireShowcase)
        {
            // Oleo ground-roll rumble & wheel brake squeal (preserved on fixed-gear and retractable types alike).
            double targetRoll = SpitfireAudioMath.ComputeGroundRollGain(s.SpeedMs, s.OnGround, _profile) * mechScale;
            _groundRollGain += (targetRoll - _groundRollGain) * smooth;
            _groundRollStep = (6.0 + 0.45 * Math.Clamp(s.SpeedMs, 0.0, 60.0)) * InvRate;

            double targetBrake = SpitfireAudioMath.ComputeBrakeSquealGain(s.SpeedMs, s.BrakeFraction, s.OnGround) * mechScale;
            _brakeSquealGain += (targetBrake - _brakeSquealGain) * smooth;
            _brakeSquealStep = (1850.0 + 380.0 * Math.Clamp(s.BrakeFraction, 0.0, 1.0)) * _dopplerRatio * InvRate;

            // Tailwheel clunk on taildraggers only (strictly suppressed on tricycle gear aircraft).
            if (!_profile.IsTricycleGear && s.OnGround)
            {
                bool touchdown = !_prevOnGround && s.SpeedMs > 4.0;
                bool tailSettle = _prevTailwheelLoad < 0.05 && s.TailwheelLoadFraction >= 0.05;
                if (touchdown || tailSettle)
                {
                    SpawnMechImpulse(0.0, 0.14, lowHz: 78.0, clickHz: 520.0, amplitude: 0.28 * mechScale, pan: 0.0);
                }
            }
        }

        if (flapMoving && !_prevFlapMoving)
        {
            _flapValveBurst = 1.0;
            SpawnMechImpulse(0.0, 0.045, lowHz: 260.0, clickHz: 2400.0, amplitude: 0.20 * mechScale, pan: -0.25);
        }
        bool flapStopDown = _prevFlapPos < 0.99 && s.FlapPosition >= 0.99;
        bool flapStopUp = _prevFlapPos > 0.01 && s.FlapPosition <= 0.01;
        if (flapStopDown || flapStopUp)
        {
            SpawnMechImpulse(0.0, 0.12, lowHz: 115.0, clickHz: 780.0, amplitude: 0.28 * mechScale, pan: 0.0);
        }
        double targetFlapGain = flapMoving ? 0.20 * mechScale : 0.0;
        _flapHissGain += (targetFlapGain - _flapHissGain) * smooth;

        bool canopyLockedClosed = _prevCanopyOpen > 0.01 && s.CanopyOpenFraction <= 0.01;
        bool canopyHitOpen = _prevCanopyOpen < 0.99 && s.CanopyOpenFraction >= 0.99;
        if (canopyLockedClosed)
        {
            SpawnMechImpulse(0.0, 0.08, lowHz: 170.0, clickHz: 2250.0, amplitude: 0.34 * mechScale, pan: 0.0);
        }
        else if (canopyHitOpen)
        {
            SpawnMechImpulse(0.0, 0.09, lowHz: 125.0, clickHz: 1100.0, amplitude: 0.22 * mechScale, pan: 0.0);
        }
        double targetCanopyGain = canopyMoving ? 0.16 * mechScale : 0.0;
        _canopySlideGain += (targetCanopyGain - _canopySlideGain) * smooth;

        _prevGearPos = s.GearPosition;
        _prevFlapPos = s.FlapPosition;
        _prevCanopyOpen = s.CanopyOpenFraction;
        _prevGearMoving = gearMoving;
        _prevFlapMoving = flapMoving;
        _prevCanopyMoving = canopyMoving;
        _prevOnGround = s.OnGround;
        _prevTailwheelLoad = s.TailwheelLoadFraction;
    }

    /// <summary>Triggers a zero-alloc procedural structural spar crack or wing/tail detachment transient.</summary>
    public void TriggerSparCrack(bool detached = false, double pan = 0.0)
    {
        _sparCrackEnv = Math.Max(_sparCrackEnv, detached ? 1.0 : 0.78);
        _sparCrackStep = (detached ? 140.0 : 195.0) * InvRate;
        SpawnMechImpulse(0.0, detached ? 0.32 : 0.20, lowHz: detached ? 82.0 : 128.0,
            clickHz: detached ? 1950.0 : 2450.0, amplitude: detached ? 0.62 : 0.48, pan: pan);
        if (detached)
            SpawnMechImpulse(0.065, 0.24, lowHz: 64.0, clickHz: 1420.0, amplitude: 0.44, pan: -pan * 0.5);
    }

    /// <summary>Triggers a zero-alloc procedural taut control-cable whip/snap transient.</summary>
    public void TriggerCableSnap(double pan = 0.0)
    {
        _cableSnapEnv = 0.95;
        _cableSnapFreqHz = 1480.0;
        SpawnMechImpulse(0.0, 0.09, lowHz: 310.0, clickHz: 2650.0, amplitude: 0.42, pan: pan);
    }

    private static double ComputeCombinedRoughness(
        double baseEngineDamage, double thermalWear, double minOilPressurePsi, int deadCylinders, bool burning)
    {
        if (!burning) return 0.0;
        double baseRough = SpitfireAudioMath.ComputeRoughRunningSeverity(baseEngineDamage, true);
        double wearRough = double.IsFinite(thermalWear) && thermalWear > 0.12
            ? Math.Clamp((thermalWear - 0.12) / 0.72, 0.0, 1.0)
            : 0.0;
        double lowOilRough = double.IsFinite(minOilPressurePsi) && minOilPressurePsi < 28.0
            ? Math.Clamp((28.0 - Math.Max(0.0, minOilPressurePsi)) / 24.0, 0.0, 1.0) * 0.92
            : 0.0;
        double cylRough = deadCylinders > 0 ? Math.Clamp(deadCylinders * 0.28, 0.0, 0.95) : 0.0;
        return Math.Clamp(Math.Max(Math.Max(baseRough, wearRough), Math.Max(lowOilRough, cylRough)), 0.0, 1.0);
    }

    private void UpdateDamageAudioCues(in SpitfireAudioFrameState s, double smooth)
    {
        double fireTarget = Math.Clamp(s.FireIntensity, 0.0, 1.0)
            * (s.CockpitView ? (0.20 + 0.16 * _canopyOpen) : 0.30 * _extAttenuation);
        _fireGain += (fireTarget - _fireGain) * smooth;
        if (fireTarget <= 1e-5 && _fireGain < 1e-4) { _fireGain = 0.0; _fireCrackleEnv = 0.0; _fireRoarLp = 0.0; }

        double flutterTarget = Math.Clamp(s.FlutterIntensity, 0.0, 1.0)
            * (s.CockpitView ? 0.36 : 0.24 * _extAttenuation);
        _flutterGain += (flutterTarget - _flutterGain) * smooth;
        if (flutterTarget <= 1e-5 && _flutterGain < 1e-4) _flutterGain = 0.0;

        double extTarget = (s.ExtinguisherDischarging ? 1.0 : 0.0)
            * (s.CockpitView ? (0.26 + 0.16 * _canopyOpen) : 0.32 * _extAttenuation);
        _extHissGain += (extTarget - _extHissGain) * smooth;
        if (extTarget <= 1e-5 && _extHissGain < 1e-4) _extHissGain = 0.0;
        if (!_prevExtDischarging && s.ExtinguisherDischarging)
        {
            _extValveBurst = 1.0;
            SpawnMechImpulse(0.0, 0.05, lowHz: 220.0, clickHz: 2300.0, amplitude: 0.26, pan: 0.0);
        }
        _prevExtDischarging = s.ExtinguisherDischarging;

        if (!_prevDetached && s.DetachmentTriggered) TriggerSparCrack(detached: true);
        else if (!_prevSparCrack && s.SparCrackTriggered) TriggerSparCrack(detached: false);
        if (!_prevCableSnap && s.CableSnapTriggered) TriggerCableSnap();
        _prevDetached = s.DetachmentTriggered;
        _prevSparCrack = s.SparCrackTriggered;
        _prevCableSnap = s.CableSnapTriggered;
    }

    private void SpawnMechImpulse(double delaySec, double durationSec, double lowHz, double clickHz, double amplitude, double pan)
    {
        ref MechImpulse m = ref _mechImpulses[_mechCursor];
        _mechCursor = (_mechCursor + 1) % MaxMechImpulses;
        var stereo = SpitfireAudioMath.ConstantPowerPan(pan);
        double dur = Math.Max(0.02, durationSec);
        m.Active = true;
        m.DelaySamples = Math.Max(0, (int)(delaySec * Rate));
        m.SamplesLeft = (int)(dur * Rate);
        m.LowStep = lowHz * InvRate;
        m.ClickStep = clickHz * InvRate;
        m.LowEnv = 0.72;
        m.LowDecay = Math.Exp(-InvRate / (dur * 0.28));
        m.ClickEnv = 0.55;
        m.ClickDecay = Math.Exp(-InvRate / 0.011);
        m.Amplitude = amplitude;
        m.PanL = stereo.Left;
        m.PanR = stereo.Right;
        m.LowPhase = 0.0;
        m.ClickPhase = 0.0;
        m.Rng = NextUInt(ref _rng) | 1u;
    }

    /// <summary>Synthesizes one 44.1 kHz stereo sample pair (strictly zero allocations).</summary>
    public void Next(out float left, out float right)
    {
        double white = NextNoise(ref _rng);

        // ===================================================================
        // STEM 1: ENGINE
        // ===================================================================
        _engineSynth.Next(out float rawEngL, out float rawEngR);
        double engL = rawEngL;
        double engR = rawEngR;

        double roughness = Math.Max(_roughSeverity, _coughFactor * 0.92);
        if (roughness > 0.01)
        {
            if (white > 0.9982 - roughness * 0.0028)
            {
                _misfireEnv = 0.25 + 0.35 * (1.0 - roughness);
                _knockEnv = Math.Min(1.0, _knockEnv + 0.35 * roughness);
            }
            _misfireEnv += (1.0 - _misfireEnv) * 0.0022;
            _knockEnv *= 0.9965;
            _knockPhase = Wrap(_knockPhase + 285.0 * InvRate);
            double knock = _knockEnv * 0.22 * (Sin(_knockPhase) * 0.65 + Sin(_knockPhase * 2.13) * 0.35) * (0.55 + 0.45 * white);
            engL = engL * _misfireEnv + knock;
            engR = engR * _misfireEnv + knock;
        }
        else { _misfireEnv = 1.0; _knockEnv = 0.0; }

        double startAux = 0.0;
        if (_boosterBuzzGain > 1e-4)
        {
            _boosterPhase = Wrap(_boosterPhase + 312.0 * InvRate);
            double saw = 2.0 * _boosterPhase - 1.0;
            startAux += _boosterBuzzGain * (0.55 * saw + 0.35 * Sin(_boosterPhase * 5.0) + 0.15 * white);
        }
        if (_starterMotorGain > 1e-4)
        {
            _starterPhase = Wrap(_starterPhase + _starterMotorStep);
            double whine = Sin(_starterPhase) * 0.65 + Sin(2.0 * _starterPhase) * 0.28 + Sin(3.0 * _starterPhase) * 0.12;
            double ripple = 0.82 + 0.18 * Sin(_chugPhase);
            startAux += _starterMotorGain * whine * ripple;
        }
        if (_chugGain > 1e-4)
        {
            _chugPhase = Wrap(_chugPhase + _chugStep);
            double sChug = Math.Max(0.0, Sin(_chugPhase));
            double s2 = sChug * sChug;
            double pulse = s2 * s2;
            startAux += _chugGain * pulse * (0.65 * Sin(_chugPhase * 11.0) + 0.35 * white);
        }
        if (_coastWhineGain > 1e-4)
        {
            _coastPhase = Wrap(_coastPhase + _coastWhineStep);
            startAux += _coastWhineGain * (Sin(_coastPhase) * 0.70 + Sin(2.0 * _coastPhase) * 0.30);
        }
        if (_seizureEnv > 1e-4)
        {
            _seizurePhase = Wrap(_seizurePhase + (620.0 * _seizureEnv + 140.0) * InvRate);
            startAux += _seizureEnv * 0.35 * (Sin(_seizurePhase) + 0.6 * white);
            _seizureEnv *= 0.99975;
        }

        engL += startAux;
        engR += startAux;

        if (!_profile.IsSpitfireShowcase)
        {
            if (_profile.IsJet)
            {
                double jetAdd = 0.0;
                if (_jetWhineGain > 1e-5)
                {
                    // Gentle compressor sheen complementing EngineSynth v2 without piercing multi-sine buzz.
                    _jetWhinePhase = Wrap(_jetWhinePhase + _jetWhineStep);
                    _jetShaftPhase = Wrap(_jetShaftPhase + _jetShaftStep);
                    double shaftMod = 0.88 + 0.12 * Sin(_jetShaftPhase);
                    double whine = (Sin(_jetWhinePhase) * 0.78
                        + Sin(2.0 * _jetWhinePhase) * 0.17
                        + Sin(3.0 * _jetWhinePhase) * 0.05) * shaftMod;
                    jetAdd += whine * _jetWhineGain * 0.42;
                }
                if (_jetEffluxGain > 1e-5)
                {
                    // Two-pole (-12 dB/oct) efflux reinforcement avoids 1-pole high-frequency static hiss.
                    _jetEffluxLp += _jetEffluxLpAlpha * (white - _jetEffluxLp);
                    _jetEffluxLp2 += _jetEffluxLpAlpha * (_jetEffluxLp - _jetEffluxLp2);
                    _jetEffluxHp += 0.006 * (_jetEffluxLp2 - _jetEffluxHp);
                    double efflux = (_jetEffluxLp2 - _jetEffluxHp) * _jetEffluxGain * 0.45;
                    jetAdd += efflux;
                }
                if (_jetStallSeverity > 0.01)
                {
                    if (white > 0.9988 - _jetStallSeverity * 0.0022)
                    {
                        _jetStallEnv = Math.Min(1.0, _jetStallEnv + 0.55 * _jetStallSeverity);
                    }
                    _jetStallEnv *= 0.9978;
                    double surge = _jetStallEnv * 0.20 * (_jetEffluxLp2 + 0.35 * Sin(_jetShaftPhase * 2.0));
                    engL = engL * (1.0 - 0.30 * _jetStallEnv) + surge;
                    engR = engR * (1.0 - 0.30 * _jetStallEnv) + surge;
                }
                else
                {
                    _jetStallEnv = 0.0;
                }
                engL += jetAdd * 0.97;
                engR += jetAdd * 1.03;
            }
            else if (_multiHarmonicGain > 1e-5)
            {
                _multiHarmonicPhase = Wrap(_multiHarmonicPhase + _multiHarmonicStep);
                _multiBeatPhase = Wrap(_multiBeatPhase + _multiBeatStep);
                double beat = 0.72 + 0.28 * Sin(_multiBeatPhase);
                double rumble = (Sin(_multiHarmonicPhase) * 0.72 + Sin(2.0 * _multiHarmonicPhase) * 0.28)
                    * beat * _multiHarmonicGain * 0.48;
                engL += rumble * 0.96;
                engR += rumble * 1.04;
            }
        }

        // Two-pole (-12 dB/oct) cockpit barrier + warm firewall/fuselage structural low-end conduction.
        _cabinLpL += _engineLpAlpha * (engL - _cabinLpL);
        _cabinLp2L += _engineLpAlpha * (_cabinLpL - _cabinLp2L);
        _cabinLpR += _engineLpAlpha * (engR - _cabinLpR);
        _cabinLp2R += _engineLpAlpha * (_cabinLpR - _cabinLp2R);
        _cabinBodyL += 0.032 * (_cabinLp2L - _cabinBodyL);
        _cabinBodyR += 0.032 * (_cabinLp2R - _cabinBodyR);
        double bodyBoost = 0.20 * (1.0 - _canopyOpen);
        double cockpitEngL = _cabinLp2L * (1.0 - _engineDryLeak * 0.45) + engL * _engineDryLeak + _cabinBodyL * bodyBoost;
        double cockpitEngR = _cabinLp2R * (1.0 - _engineDryLeak * 0.45) + engR * _engineDryLeak + _cabinBodyR * bodyBoost;

        double extMono = 0.5 * (engL + engR);
        _extAirLpL += _extAirLpAlpha * (extMono * _extPanL * 1.41421356 - _extAirLpL);
        _extAirLpR += _extAirLpAlpha * (extMono * _extPanR * 1.41421356 - _extAirLpR);
        double extEngL = _extAirLpL * _extAttenuation;
        double extEngR = _extAirLpR * _extAttenuation;

        double stemEngL = extEngL + _cockpitMix * (cockpitEngL - extEngL);
        double stemEngR = extEngR + _cockpitMix * (cockpitEngR - extEngR);

        _recoilRattleEnv *= 0.9985;
        if (_panelRattleGain > 1e-4)
        {
            _panelPhase = Wrap(_panelPhase + 148.0 * InvRate);
            double rattleSrc = white * (0.45 + 0.55 * Math.Abs(Sin(_panelPhase)));
            _panelLp += 0.14 * (rattleSrc - _panelLp);
            _panelBp += 0.035 * (_panelLp - _panelBp);
            double rattle = (_panelLp - _panelBp) * _panelRattleGain;
            stemEngL += rattle * 0.95;
            stemEngR += rattle * 1.05;
        }

        // ===================================================================
        // STEM 2: WEAPONS
        // ===================================================================
        double rawWepL = 0.0;
        double rawWepR = 0.0;
        double crackTrans = 1.0 - _cockpitMix * (0.66 - 0.44 * _canopyOpen);
        for (int i = 0; i < MaxGunVoices; i++)
        {
            ref GunVoice v = ref _guns[i];
            if (!v.Active) continue;
            if (--v.SamplesLeft <= 0) { v.Active = false; continue; }

            double gWhite = NextNoise(ref v.Rng);
            v.ThumpPhase = Wrap(v.ThumpPhase + v.EndStep + v.PitchSpanStep * v.PitchEnv);
            double thump = Sin(v.ThumpPhase) * v.ThumpEnv;
            v.PitchEnv *= v.PitchDecay;
            v.ThumpEnv *= v.ThumpDecay;

            v.CrackLp += v.CrackCut * (gWhite - v.CrackLp);
            v.CrackHp += 0.04 * (v.CrackLp - v.CrackHp);
            double crack = (v.CrackLp - v.CrackHp) * v.CrackEnv;
            v.CrackEnv *= v.CrackDecay;

            int age = v.AgeSamples++;
            double bolt = age < 265 ? (gWhite - v.CrackLp) * (1.0 - age * (1.0 / 265.0)) * 0.22 : 0.0;

            double tinkle = 0.0;
            if (age >= v.CaseDelaySamples)
            {
                v.CasePhase1 = Wrap(v.CasePhase1 + v.CaseStep1);
                v.CasePhase2 = Wrap(v.CasePhase2 + v.CaseStep2);
                tinkle = v.CaseEnv * (Sin(v.CasePhase1) + 0.65 * Sin(v.CasePhase2));
                v.CaseEnv *= v.CaseDecay;
            }

            double sample = thump + crack * crackTrans + bolt + tinkle;
            rawWepL += sample * v.PanL;
            rawWepR += sample * v.PanR;
        }

        _gunMuffleL += _wepMuffleAlpha * (rawWepL - _gunMuffleL);
        _gunMuffleR += _wepMuffleAlpha * (rawWepR - _gunMuffleR);
        double cockWepL = _gunMuffleL * 0.72 + rawWepL * 0.28;
        double cockWepR = _gunMuffleR * 0.72 + rawWepR * 0.28;

        _gunExtAirL += _extAirLpAlpha * (rawWepL - _gunExtAirL);
        _gunExtAirR += _extAirLpAlpha * (rawWepR - _gunExtAirR);
        double extWepL = _gunExtAirL * _extAttenuation;
        double extWepR = _gunExtAirR * _extAttenuation;

        double stemWepL = extWepL + _cockpitMix * (cockWepL - extWepL);
        double stemWepR = extWepR + _cockpitMix * (cockWepR - extWepR);

        // ===================================================================
        // STEM 3: AIRFRAME
        // ===================================================================
        double airL = 0.0;
        double airR = 0.0;

        double wNoise = NextNoise(ref _rng);
        _windClosedLp += _windLpAlpha * (wNoise - _windClosedLp);
        _windRumbleLp += 0.020 * (wNoise - _windRumbleLp);
        double windClosed = (_windClosedLp - _windRumbleLp * 0.65) * _windClosedGain
            + _windRumbleLp * _windRumbleGain;

        double windOpen = 0.0;
        if (_windOpenGain > 1e-4)
        {
            if (++_windGustCounter > 2400)
            {
                _windGustCounter = 0;
                _windGustTarget = 0.55 + 0.75 * ((NextUInt(ref _rng) & 0xFF) * (1.0 / 255.0));
            }
            _windGustLfo += 0.0022 * (_windGustTarget - _windGustLfo);
            _windOpenLp += 0.24 * (wNoise - _windOpenLp);
            _windOpenHp += 0.018 * (_windOpenLp - _windOpenHp);
            windOpen = (_windOpenLp - _windOpenHp) * _windOpenGain * _windGustLfo;
        }
        double wNoiseR = NextNoise(ref _rng);
        airL += windClosed + windOpen;
        airR += windClosed * 0.96 + windOpen * 0.92 + (wNoiseR - wNoise) * 0.04 * (_windClosedGain + _windOpenGain);

        if (_buffetGain > 1e-4)
        {
            _buffetPhase = Wrap(_buffetPhase + (_profile.IsSpitfireShowcase ? 19.5 * InvRate : _buffetStep));
            double mod = 0.45 + 0.55 * Sin(_buffetPhase) * Sin(_buffetPhase * 0.63);
            _buffetLp += 0.032 * (wNoise - _buffetLp);
            double shudder = _buffetLp * _buffetGain * 0.58 * mod;
            airL += shudder;
            airR += shudder * 0.94;
        }

        if (_gStressGain > 1e-4)
        {
            _gGroanPhase = Wrap(_gGroanPhase + _gGroanStep);
            double groan = (Sin(_gGroanPhase) * 0.60 + Sin(_gGroanPhase * 1.47) * 0.40) * _gStressGain * 0.085;
            if (wNoise > 0.9994 - _gStressGain * 0.0009)
            {
                _gCreakEnv = Math.Min(1.0, _gCreakEnv + 0.65 * _gStressGain);
            }
            _gCreakEnv *= 0.996;
            _gCreakPhase = Wrap(_gCreakPhase + 1340.0 * InvRate);
            double creak = _gCreakEnv * 0.11 * Sin(_gCreakPhase);
            airL += groan + creak * 0.85;
            airR += groan + creak * 1.15;
        }

        if (_diveGain > 1e-4)
        {
            double high = wNoise - _diveSvfLow - 0.14 * _diveSvfBand;
            _diveSvfBand = Math.Clamp(_diveSvfBand + _diveSvfF * high, -4.0, 4.0);
            _diveSvfLow = Math.Clamp(_diveSvfLow + _diveSvfF * _diveSvfBand, -4.0, 4.0);
            _divePhase = Wrap(_divePhase + _diveStep);
            double whistle = (_diveSvfBand * 0.38 + Sin(_divePhase) * 0.14) * _diveGain;
            airL += whistle;
            airR += whistle;
        }
        if (_diveSirenGain > 1e-5) RenderDiveSiren(ref airL, ref airR);

        if (_gearPumpGain > 1e-4)
        {
            _gearPumpPhase = Wrap(_gearPumpPhase + _gearPumpStep);
            double pump = Sin(_gearPumpPhase) * 0.55 + Sin(2.0 * _gearPumpPhase) * 0.30 + Sin(3.0 * _gearPumpPhase) * 0.15;
            _gearHissLp += 0.22 * (wNoise - _gearHissLp);
            double hyd = _gearPumpGain * (0.65 * pump + 0.35 * _gearHissLp);
            airL += hyd * 0.92;
            airR += hyd * 1.08;
        }
        if (_flapHissGain > 1e-4 || _flapValveBurst > 1e-4)
        {
            _flapHissLp += 0.58 * (wNoise - _flapHissLp);
            _flapHissHp += 0.24 * (_flapHissLp - _flapHissHp);
            double hiss = (_flapHissLp - _flapHissHp) * (_flapHissGain * 1.35 + _flapValveBurst * 0.38);
            _flapValveBurst *= 0.9990;
            airL += hiss;
            airR += hiss;
        }
        if (_canopySlideGain > 1e-4)
        {
            _canopyRollerPhase = Wrap(_canopyRollerPhase + 24.0 * InvRate);
            _canopySlideLp += 0.32 * (wNoise - _canopySlideLp);
            _canopySlideHp += 0.10 * (_canopySlideLp - _canopySlideHp);
            double scrape = (_canopySlideLp - _canopySlideHp)
                * (0.65 + 0.35 * Sin(_canopyRollerPhase)) * _canopySlideGain * 1.25;
            airL += scrape;
            airR += scrape;
        }

        if (!_profile.IsSpitfireShowcase)
        {
            if (_groundRollGain > 1e-4)
            {
                _groundRollPhase = Wrap(_groundRollPhase + _groundRollStep);
                _groundRollLp += 0.025 * (wNoise - _groundRollLp);
                double oleoMod = 0.65 + 0.35 * Sin(_groundRollPhase) * Sin(_groundRollPhase * 1.37);
                double roll = _groundRollLp * _groundRollGain * oleoMod;
                airL += roll * 0.95;
                airR += roll * 1.05;
            }
            if (_brakeSquealGain > 1e-4)
            {
                _brakeSquealPhase = Wrap(_brakeSquealPhase + _brakeSquealStep);
                _brakeSquealLp += 0.20 * (wNoise - _brakeSquealLp);
                double squealTone = Sin(_brakeSquealPhase) * 0.68 + Sin(1.48 * _brakeSquealPhase) * 0.32;
                double squeal = squealTone * (0.55 + 0.45 * Math.Abs(_brakeSquealLp)) * _brakeSquealGain;
                airL += squeal * 0.92;
                airR += squeal * 1.08;
            }
        }

        for (int i = 0; i < MaxMechImpulses; i++)
        {
            ref MechImpulse m = ref _mechImpulses[i];
            if (!m.Active) continue;
            if (m.DelaySamples > 0) { m.DelaySamples--; continue; }
            if (--m.SamplesLeft <= 0) { m.Active = false; continue; }
            m.LowPhase = Wrap(m.LowPhase + m.LowStep);
            m.ClickPhase = Wrap(m.ClickPhase + m.ClickStep);
            double mNoise = NextNoise(ref m.Rng);
            double sig = m.Amplitude * (Sin(m.LowPhase) * m.LowEnv + (Sin(m.ClickPhase) * 0.55 + mNoise * 0.45) * m.ClickEnv);
            m.LowEnv *= m.LowDecay;
            m.ClickEnv *= m.ClickDecay;
            airL += sig * m.PanL;
            airR += sig * m.PanR;
        }

        for (int i = 0; i < MaxImpactVoices; i++)
        {
            ref ImpactVoice v = ref _impacts[i];
            if (!v.Active) continue;
            if (--v.SamplesLeft <= 0) { v.Active = false; continue; }
            v.P1 = Wrap(v.P1 + v.F1);
            v.P2 = Wrap(v.P2 + v.F2);
            v.P3 = Wrap(v.P3 + v.F3);
            v.P4 = Wrap(v.P4 + v.F4);
            double iNoise = NextNoise(ref v.Rng);
            int age = v.AgeSamples++;
            double puncture = age < 220 ? iNoise * (1.0 - age * (1.0 / 220.0)) * 0.65 : 0.0;
            double clang = Sin(v.P1) * v.E1 + Sin(v.P2) * v.E2 + Sin(v.P3) * v.E3 + Sin(v.P4) * v.E4;
            v.E1 *= v.D1; v.E2 *= v.D2; v.E3 *= v.D3; v.E4 *= v.D4;
            double sig = (puncture + clang) * v.Strength;
            airL += sig * v.PanL;
            airR += sig * v.PanR;
        }

        if (_glycolGain > 1e-4)
        {
            _glycolBubblePhase = Wrap(_glycolBubblePhase + 8.5 * InvRate);
            double sputter = 0.72 + 0.28 * Sin(_glycolBubblePhase) * Sin(_glycolBubblePhase * 0.41 + 0.25);
            _glycolLp += 0.68 * (wNoise - _glycolLp);
            _glycolHp += 0.30 * (_glycolLp - _glycolHp);
            double steam = (_glycolLp - _glycolHp) * _glycolGain * 1.45 * sputter;
            airL += steam * 0.85;
            airR += steam * 1.15;
        }
        if (_fireGain > 1e-4)
        {
            _fireRoarLp += 0.042 * (wNoise - _fireRoarLp);
            if (wNoise > 0.9975) _fireCrackleEnv = 1.0;
            _fireCrackleEnv *= 0.985;
            double fireSig = (_fireRoarLp * 0.75 + _fireCrackleEnv * wNoise * 0.35) * _fireGain;
            airL += fireSig;
            airR += fireSig;
        }
        if (_flutterGain > 1e-4)
        {
            _flutterPhase = Wrap(_flutterPhase + 41.0 * InvRate);
            _flutterLp += 0.16 * (wNoise - _flutterLp);
            _flutterHp += 0.028 * (_flutterLp - _flutterHp);
            double buzz = (Sin(_flutterPhase) * 0.55 + Sin(_flutterPhase * 2.04) * 0.30 + (_flutterLp - _flutterHp) * 0.95)
                * (0.65 + 0.35 * Sin(_flutterPhase * 0.31)) * _flutterGain;
            airL += buzz * 0.92;
            airR += buzz * 1.08;
        }
        if (_extHissGain > 1e-4 || _extValveBurst > 1e-4)
        {
            _extHissLp += 0.64 * (wNoise - _extHissLp);
            _extHissHp += 0.28 * (_extHissLp - _extHissHp);
            double extSig = (_extHissLp - _extHissHp) * (_extHissGain * 1.45 + _extValveBurst * 0.42);
            _extValveBurst *= 0.9988;
            airL += extSig * 1.05;
            airR += extSig * 0.95;
        }
        if (_sparCrackEnv > 1e-4)
        {
            _sparCrackPhase = Wrap(_sparCrackPhase + _sparCrackStep);
            _sparCrackLp += 0.35 * (wNoise - _sparCrackLp);
            double tear = (_sparCrackLp * 0.65 + Sin(_sparCrackPhase) * 0.45 + Sin(_sparCrackPhase * 3.17) * 0.25)
                * _sparCrackEnv * 0.42;
            _sparCrackEnv *= 0.9991;
            airL += tear * 1.08;
            airR += tear * 0.92;
        }
        if (_cableSnapEnv > 1e-4)
        {
            _cableSnapFreqHz = Math.Max(280.0, _cableSnapFreqHz * 0.9992);
            _cableSnapPhase = Wrap(_cableSnapPhase + _cableSnapFreqHz * InvRate);
            double twang = (Sin(_cableSnapPhase) * 0.68 + Sin(_cableSnapPhase * 2.72) * 0.32) * _cableSnapEnv * 0.34;
            _cableSnapEnv *= 0.9984;
            airL += twang * 0.94;
            airR += twang * 1.06;
        }

        // ===================================================================
        // STEM 4: AMBIENCE & NEARBY AIRCRAFT
        // ===================================================================
        double ambL = 0.0;
        double ambR = 0.0;

        if (_radioGain > 1e-5)
        {
            double rNoise = NextNoise(ref _rng);
            _radioLp += 0.34 * (rNoise - _radioLp);
            _radioHp += 0.055 * (_radioLp - _radioHp);
            double radio = (_radioLp - _radioHp) * _radioGain;
            ambL += radio;
            ambR += radio;
        }
        if (_oxygenGain > 1e-5)
        {
            _oxygenBreathPhase = Wrap(_oxygenBreathPhase + 0.24 * InvRate);
            double inhale = _oxygenBreathPhase < 0.32 ? Sin(_oxygenBreathPhase * (0.5 / 0.32)) : 0.0;
            _oxygenLp += 0.42 * (wNoise - _oxygenLp);
            _oxygenHp += 0.16 * (_oxygenLp - _oxygenHp);
            double oxy = (_oxygenLp - _oxygenHp) * inhale * _oxygenGain;
            ambL += oxy;
            ambR += oxy;
        }

        for (int i = 0; i < MaxRemoteVoices; i++)
        {
            ref RemoteVoice rv = ref _remotes[i];
            if (!rv.Active || rv.Gain < 1e-5)
            {
                continue;
            }
            rv.CyclePhase = Wrap(rv.CyclePhase + rv.CycleStep);
            rv.PropPhase = Wrap(rv.PropPhase + rv.PropStep);
            double rWhite = NextNoise(ref rv.Rng);
            rv.RoarLpState += 0.18 * (rWhite - rv.RoarLpState);
            double raw = rv.IsJet
                ? (0.30 * Sin(rv.CyclePhase) + 0.14 * Sin(2.0 * rv.CyclePhase)) * (0.90 + 0.10 * Sin(rv.PropPhase))
                    + 0.62 * rv.RoarLpState
                : 0.42 * Sin(rv.PropPhase) + 0.24 * Sin(2.0 * rv.PropPhase)
                    + 0.28 * Sin(rv.CyclePhase) + 0.14 * Sin(2.0 * rv.CyclePhase)
                    + 0.36 * rv.RoarLpState;
            rv.AirLpState += rv.AirLpAlpha * (raw - rv.AirLpState);
            double sig = rv.AirLpState * rv.Gain;
            ambL += sig * rv.PanL;
            ambR += sig * rv.PanR;
        }

        // ===================================================================
        // MASTER MIX + SOFT PEAK LIMITER + METERING
        // ===================================================================
        double eL = stemEngL * SpitfireAudioMath.BusEngineGain;
        double eR = stemEngR * SpitfireAudioMath.BusEngineGain;
        double wL = stemWepL * SpitfireAudioMath.BusWeaponsGain;
        double wR = stemWepR * SpitfireAudioMath.BusWeaponsGain;
        double aL = airL * SpitfireAudioMath.BusAirframeGain;
        double aR = airR * SpitfireAudioMath.BusAirframeGain;
        double bL = ambL * SpitfireAudioMath.BusAmbienceGain;
        double bR = ambR * SpitfireAudioMath.BusAmbienceGain;

        double mixL = SpitfireAudioMath.SoftLimit(eL + wL + aL + bL);
        double mixR = SpitfireAudioMath.SoftLimit(eR + wR + aR + bR);

        _meter.SampleCount++;
        double peak = Math.Max(Math.Abs(mixL), Math.Abs(mixR));
        if (peak > _meter.MasterPeak) _meter.MasterPeak = peak;
        if (peak >= 0.9999) _meter.ClippedSamples++;
        _meter.MasterSumSq += mixL * mixL + mixR * mixR;
        _meter.EngineSumSq += eL * eL + eR * eR;
        _meter.WeaponsSumSq += wL * wL + wR * wR;
        _meter.AirframeSumSq += aL * aL + aR * aR;
        _meter.AmbienceSumSq += bL * bL + bR * bR;

        left = (float)mixL;
        right = (float)mixR;
    }

    private static double Sin(double phase)
    {
        double p = phase - Math.Floor(phase);
        double offset = p * SineTableSize;
        int idx = (int)offset;
        return SineTable[idx] + (offset - idx) * (SineTable[idx + 1] - SineTable[idx]);
    }

    private static double Wrap(double phase) => phase - Math.Floor(phase);

    private static uint NextUInt(ref uint seed)
    {
        seed ^= seed << 13;
        seed ^= seed >> 17;
        seed ^= seed << 5;
        return seed;
    }

    private static double NextNoise(ref uint seed) => NextUInt(ref seed) * (2.0 / uint.MaxValue) - 1.0;
}
