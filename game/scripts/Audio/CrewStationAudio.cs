using System;

namespace IronSkies.Game;

/// <summary>
/// Diegetic one-shot mechanical and weapon cues played inside a manned defensive gunner
/// station (ADR-0046 Pillar 6 / Spec 0095 Step 7).
/// </summary>
public enum GunnerAudioCue : byte
{
    BreechShot = 0,
    BrassClink = 1,
    InterrupterCutoutClick = 2,
    DrumReloadStart = 3,
    DrumReloadComplete = 4,
    OverheatStop = 5,
}

/// <summary>
/// Zero-allocation 44.1 kHz procedural stereo DSP processor for non-pilot crew stations
/// (enclosed turrets, bombardier noses, observer cabins, and open-slipstream waist/dorsal
/// hatches). Transparently bypassed in pilot cockpit / chase views so existing showcase
/// soundscape output stays bit-identical.
/// </summary>
internal sealed class CrewStationAudio
{
    public const int SampleRate = EngineSynth.Rate;
    private const double InvRate = 1.0 / SampleRate;
    private const int SineTableSize = 2048;
    private const int MaxCueVoices = 12;

    // Interrupter solenoid rate limit: ~5 Hz clean dead-click cadence (200 ms).
    private const long CutoutMinIntervalSamples = SampleRate / 5;
    // Overheat stop lock-up rate limit: 450 ms minimum interval.
    private const long OverheatMinIntervalSamples = (SampleRate * 45) / 100;

    private static readonly float[] SineTable = BuildSineTable();

    private struct CueVoice
    {
        public bool Active;
        public GunnerAudioCue Kind;
        public int DelaySamples;
        public int SamplesLeft;
        public int AgeSamples;
        public int SecondaryDelaySamples;
        public bool SecondaryTriggered;
        public double PanL;
        public double PanR;
        public double Gain;
        public double TonePhase1;
        public double TonePhase2;
        public double ToneStep1;
        public double ToneSpanStep1;
        public double ToneStep2;
        public double PitchEnv;
        public double PitchDecay;
        public double ToneEnv1;
        public double ToneDecay1;
        public double ToneEnv2;
        public double ToneDecay2;
        public double NoiseEnv;
        public double NoiseDecay;
        public double NoiseCut;
        public double NoiseLp;
        public double NoiseLp2;
        public double NoiseHp;
        public double NoiseHpCut;
        public double ShockGain;
        public double ShockPosSec;
        public double ShockDecayExp;
        public double ShockHpPrevX;
        public double ShockHpPrevY;
        public double BoomEnv;
        public double BoomDecay;
        public double BoomCut;
        public double BoomLp1;
        public double BoomLp2;
        public double BodyDrive;
        public uint Rng;
    }

    private readonly CueVoice[] _voices = new CueVoice[MaxCueVoices];
    private int _voiceCursor;
    private int _activeVoiceCount;
    private long _sampleClock;
    private long _lastCutoutSample = -CutoutMinIntervalSamples;
    private long _lastOverheatSample = -OverheatMinIntervalSamples;
    private uint _rng = 0x7A4D3E19u;

    // Aircraft reference longitudinal engine position (body +X forward).
    private double _engineRefBodyX = 2.0;

    // Target station acoustics parameters (written on main thread under _synthLock).
    private bool _inInteriorStation;
    private bool _isOpenSlipstream;
    private double _targetStationBlend;
    private double _targetEngineGain = 1.0;
    private double _targetEnginePanBias;
    private double _targetStationLpAlpha = 0.20;
    private double _targetStationDryLeak = 0.14;
    private double _targetSlipstreamGain;
    private double _targetSlipstreamLpAlpha = 0.16;

    // Smoothed station acoustics DSP states (advanced at 44.1 kHz).
    private double _stationBlend;
    private double _engineGain = 1.0;
    private double _enginePanBias;
    private double _stationLpAlpha = 0.20;
    private double _stationDryLeak = 0.14;
    private double _stationLpL;
    private double _stationLpR;

    // Open-slipstream turbulent wind roar DSP states.
    private double _slipstreamGain;
    private double _slipstreamLpAlpha = 0.16;
    private double _slipLpL;
    private double _slipHpL;
    private double _slipLpR;
    private double _slipHpR;
    private double _slipRumbleLp;
    private double _slipGustLfo = 0.85;
    private double _slipGustTarget = 0.85;
    private int _slipGustCounter;

    // Powered turret hydraulic/electric motor hum DSP states.
    private double _targetMotorGain;
    private double _targetMotorStep = 240.0 * InvRate;
    private double _motorGain;
    private double _motorStep = 240.0 * InvRate;
    private double _motorPhase;
    private double _motorHissLp;
    private double _motorHissHp;

    // Per-sample one-pole smoother coefficients (~38 ms acoustic transition, ~25 ms motor).
    private static readonly double ParamSmooth = 1.0 - Math.Exp(-InvRate / 0.038);
    private static readonly double MotorSmooth = 1.0 - Math.Exp(-InvRate / 0.025);

    public bool InInteriorStation => _inInteriorStation;
    public bool IsOpenSlipstream => _isOpenSlipstream;

    public void SetEngineReferenceX(float meanEngineBodyX)
    {
        _engineRefBodyX = float.IsFinite(meanEngineBodyX) ? meanEngineBodyX : 2.0;
    }

    public void Reset()
    {
        _inInteriorStation = false;
        _isOpenSlipstream = false;
        _targetStationBlend = 0.0;
        _targetEngineGain = 1.0;
        _targetEnginePanBias = 0.0;
        _targetStationLpAlpha = 0.20;
        _targetStationDryLeak = 0.14;
        _targetSlipstreamGain = 0.0;
        _targetSlipstreamLpAlpha = 0.16;
        _stationBlend = 0.0;
        _engineGain = 1.0;
        _enginePanBias = 0.0;
        _stationLpL = 0.0;
        _stationLpR = 0.0;
        _slipstreamGain = 0.0;
        _slipLpL = _slipHpL = _slipLpR = _slipHpR = _slipRumbleLp = 0.0;
        _targetMotorGain = 0.0;
        _motorGain = 0.0;
        _motorPhase = 0.0;
        _motorHissLp = _motorHissHp = 0.0;
        _activeVoiceCount = 0;
        for (int i = 0; i < MaxCueVoices; i++)
        {
            _voices[i].Active = false;
        }
    }

    /// <summary>
    /// Updates station acoustic filtering, longitudinal engine attenuation, and open-slipstream
    /// wind roar. Zero allocations.
    /// </summary>
    public void SetAcoustics(
        bool inInteriorStation,
        bool isOpenSlipstream,
        float stationBodyX,
        float stationBodyY,
        float iasMs)
    {
        _inInteriorStation = inInteriorStation;
        _isOpenSlipstream = inInteriorStation && isOpenSlipstream;

        if (!inInteriorStation)
        {
            _targetStationBlend = 0.0;
            _targetEngineGain = 1.0;
            _targetEnginePanBias = 0.0;
            _targetSlipstreamGain = 0.0;
            return;
        }

        double x = float.IsFinite(stationBodyX) ? stationBodyX : 0.0;
        double y = float.IsFinite(stationBodyY) ? stationBodyY : 0.0;
        double ias = float.IsFinite(iasMs) && iasMs > 0.0 ? iasMs : 0.0;

        // Longitudinal distance from mean engine plane: tail turret (~10-14 m aft) hears
        // noticeably distant, deeply muffled engines compared to nose/top turrets near props.
        double dx = Math.Abs(x - _engineRefBodyX);
        double distNorm = Math.Clamp((dx - 1.2) / 12.0, 0.0, 1.25);
        double distGain = 1.0 / (1.0 + 0.058 * Math.Max(0.0, dx - 1.2));

        _targetStationBlend = 1.0;
        _targetEnginePanBias = Math.Clamp(y * 0.065, -0.22, 0.22);

        if (isOpenSlipstream)
        {
            _targetEngineGain = Math.Clamp(distGain * 1.12, 0.62, 1.04);
            double openCutoffHz = 5200.0 - 1700.0 * Math.Min(1.0, distNorm);
            _targetStationLpAlpha = SpitfireAudioMath.OnePoleAlpha(openCutoffHz);
            _targetStationDryLeak = 0.50;

            double u = Math.Clamp((ias - 10.0) / 115.0, 0.0, 1.35);
            double uPow = u * Math.Sqrt(u);
            _targetSlipstreamGain = 0.20 * uPow;
            double windCutoffHz = 580.0 + 2350.0 * Math.Clamp(u, 0.0, 1.2);
            _targetSlipstreamLpAlpha = SpitfireAudioMath.OnePoleAlpha(windCutoffHz);
        }
        else
        {
            _targetEngineGain = Math.Clamp(distGain, 0.54, 1.00);
            // Enclosed bomber turret / bombardier nose / observer cabin attenuation:
            // nose/top ~1,350 Hz, mid-fuselage ~850 Hz, tail turret ~480 Hz.
            double closedCutoffHz = 1350.0 - 870.0 * Math.Min(1.0, distNorm);
            _targetStationLpAlpha = SpitfireAudioMath.OnePoleAlpha(closedCutoffHz);
            _targetStationDryLeak = 0.16 - 0.08 * Math.Min(1.0, distNorm);
            _targetSlipstreamGain = 0.0;
        }
    }

    /// <summary>
    /// Updates subtle hydraulic/electric turret drive hum scaled smoothly by |omega|.
    /// Zero allocations.
    /// </summary>
    public void UpdateTurretMotorHum(bool powered, float angularSpeedDegPerSec, bool activeInStation)
    {
        if (!powered || !activeInStation || !float.IsFinite(angularSpeedDegPerSec))
        {
            _targetMotorGain = 0.0;
            return;
        }

        double absRate = Math.Abs(angularSpeedDegPerSec);
        if (absRate < 0.4)
        {
            _targetMotorGain = 0.0;
            return;
        }

        double norm = Math.Clamp((absRate - 0.4) / 38.0, 0.0, 1.0);
        double ramp = Math.Min(1.0, (absRate - 0.4) / 3.0);
        _targetMotorGain = 0.070 * (0.28 + 0.72 * norm) * ramp;
        double hz = 215.0 + 305.0 * norm;
        _targetMotorStep = hz * InvRate;
    }

    /// <summary>
    /// Triggers one diegetic gunner station mechanical/weapon cue (zero allocations).
    /// Rate-limits <see cref="GunnerAudioCue.InterrupterCutoutClick"/> (~5 Hz) and
    /// <see cref="GunnerAudioCue.OverheatStop"/> (~2.2 Hz) cleanly.
    /// </summary>
    public void PlayCue(GunnerAudioCue cue, float caliberMm = 12.7f, float stereoPan = 0.0f)
    {
        if (cue == GunnerAudioCue.InterrupterCutoutClick)
        {
            if (_sampleClock - _lastCutoutSample < CutoutMinIntervalSamples)
            {
                return;
            }
            _lastCutoutSample = _sampleClock;
        }
        else if (cue == GunnerAudioCue.OverheatStop)
        {
            if (_sampleClock - _lastOverheatSample < OverheatMinIntervalSamples)
            {
                return;
            }
            _lastOverheatSample = _sampleClock;
        }

        double cal = float.IsFinite(caliberMm) && caliberMm > 1.0f ? caliberMm : 12.7;
        double pan = float.IsFinite(stereoPan) ? Math.Clamp(stereoPan, -0.85, 0.85) : 0.0;
        var stereo = SpitfireAudioMath.ConstantPowerPan(pan);

        ref CueVoice v = ref AllocateVoice();
        uint seed = NextUInt(ref _rng);
        double jitter = 0.965 + (seed & 0xFFu) * (0.07 / 255.0);

        v.Kind = cue;
        v.DelaySamples = 0;
        v.AgeSamples = 0;
        v.SecondaryDelaySamples = 0;
        v.SecondaryTriggered = false;
        v.PanL = stereo.Left;
        v.PanR = stereo.Right;
        v.TonePhase1 = 0.0;
        v.TonePhase2 = 0.0;
        v.NoiseLp = 0.0;
        v.NoiseHp = 0.0;
        v.Rng = seed | 1u;

        switch (cue)
        {
            case GunnerAudioCue.BreechShot:
                ConfigureBreechShot(ref v, cal, jitter);
                break;

            case GunnerAudioCue.BrassClink:
                ConfigureBrassClink(ref v, cal, jitter, seed);
                break;

            case GunnerAudioCue.InterrupterCutoutClick:
                v.SamplesLeft = (int)(0.026 * SampleRate);
                v.Gain = 0.34;
                v.ToneStep1 = 250.0 * jitter * InvRate;
                v.ToneSpanStep1 = 120.0 * InvRate;
                v.ToneStep2 = 1850.0 * jitter * InvRate;
                v.PitchEnv = 1.0;
                v.PitchDecay = Math.Exp(-InvRate / 0.005);
                v.ToneEnv1 = 0.50;
                v.ToneDecay1 = Math.Exp(-InvRate / 0.006);
                v.ToneEnv2 = 0.72;
                v.ToneDecay2 = Math.Exp(-InvRate / 0.0045);
                v.NoiseEnv = 0.48;
                v.NoiseDecay = Math.Exp(-InvRate / 0.0035);
                v.NoiseCut = 0.58;
                break;

            case GunnerAudioCue.DrumReloadStart:
                v.SamplesLeft = (int)(0.175 * SampleRate);
                v.SecondaryDelaySamples = (int)(0.055 * SampleRate);
                v.Gain = 0.32;
                v.ToneStep1 = 235.0 * jitter * InvRate;
                v.ToneSpanStep1 = 90.0 * InvRate;
                v.ToneStep2 = 1920.0 * jitter * InvRate;
                v.PitchEnv = 1.0;
                v.PitchDecay = Math.Exp(-InvRate / 0.015);
                v.ToneEnv1 = 0.58;
                v.ToneDecay1 = Math.Exp(-InvRate / 0.028);
                v.ToneEnv2 = 0.45;
                v.ToneDecay2 = Math.Exp(-InvRate / 0.010);
                v.NoiseEnv = 0.34;
                v.NoiseDecay = Math.Exp(-InvRate / 0.050);
                v.NoiseCut = 0.42;
                break;

            case GunnerAudioCue.DrumReloadComplete:
                v.SamplesLeft = (int)(0.285 * SampleRate);
                v.SecondaryDelaySamples = (int)(0.115 * SampleRate);
                v.Gain = 0.36;
                v.ToneStep1 = 185.0 * jitter * InvRate;
                v.ToneSpanStep1 = 80.0 * InvRate;
                v.ToneStep2 = 1480.0 * jitter * InvRate;
                v.PitchEnv = 1.0;
                v.PitchDecay = Math.Exp(-InvRate / 0.016);
                v.ToneEnv1 = 0.70;
                v.ToneDecay1 = Math.Exp(-InvRate / 0.032);
                v.ToneEnv2 = 0.48;
                v.ToneDecay2 = Math.Exp(-InvRate / 0.012);
                v.NoiseEnv = 0.30;
                v.NoiseDecay = Math.Exp(-InvRate / 0.022);
                v.NoiseCut = 0.48;
                break;

            case GunnerAudioCue.OverheatStop:
                v.SamplesLeft = (int)(0.260 * SampleRate);
                v.Gain = 0.34;
                v.ToneStep1 = 410.0 * jitter * InvRate;
                v.ToneSpanStep1 = 160.0 * InvRate;
                v.ToneStep2 = 2250.0 * jitter * InvRate;
                v.PitchEnv = 1.0;
                v.PitchDecay = Math.Exp(-InvRate / 0.010);
                v.ToneEnv1 = 0.55;
                v.ToneDecay1 = Math.Exp(-InvRate / 0.018);
                v.ToneEnv2 = 0.30;
                v.ToneDecay2 = Math.Exp(-InvRate / 0.012);
                v.NoiseEnv = 0.55;
                v.NoiseDecay = Math.Exp(-InvRate / 0.095);
                v.NoiseCut = 0.72;
                break;
        }
    }

    /// <summary>
    /// Processes one 44.1 kHz stereo sample pair in place. Returns immediately with zero
    /// modification when not inside a non-pilot crew station and no cues/hum are active.
    /// </summary>
    public void ProcessSample(ref float left, ref float right)
    {
        _sampleClock++;

        if (!_inInteriorStation
            && _stationBlend <= 1e-5
            && _slipstreamGain <= 1e-5
            && _motorGain <= 1e-5
            && _activeVoiceCount == 0)
        {
            return;
        }

        // Smooth station acoustic parameters sample-by-sample for click-free transitions.
        _stationBlend += (_targetStationBlend - _stationBlend) * ParamSmooth;
        _engineGain += (_targetEngineGain - _engineGain) * ParamSmooth;
        _enginePanBias += (_targetEnginePanBias - _enginePanBias) * ParamSmooth;
        _stationLpAlpha += (_targetStationLpAlpha - _stationLpAlpha) * ParamSmooth;
        _stationDryLeak += (_targetStationDryLeak - _stationDryLeak) * ParamSmooth;
        _slipstreamGain += (_targetSlipstreamGain - _slipstreamGain) * ParamSmooth;
        _slipstreamLpAlpha += (_targetSlipstreamLpAlpha - _slipstreamLpAlpha) * ParamSmooth;
        _motorGain += (_targetMotorGain - _motorGain) * MotorSmooth;
        _motorStep += (_targetMotorStep - _motorStep) * MotorSmooth;

        double outL = left;
        double outR = right;

        // 1. Interior station low-pass attenuation & longitudinal engine distance shift.
        if (_stationBlend > 1e-5)
        {
            _stationLpL += _stationLpAlpha * (outL - _stationLpL);
            _stationLpR += _stationLpAlpha * (outR - _stationLpR);
            double filtL = (_stationLpL * (1.0 - _stationDryLeak) + outL * _stationDryLeak)
                * _engineGain * (1.0 - _enginePanBias);
            double filtR = (_stationLpR * (1.0 - _stationDryLeak) + outR * _stationDryLeak)
                * _engineGain * (1.0 + _enginePanBias);
            outL += _stationBlend * (filtL - outL);
            outR += _stationBlend * (filtR - outR);
        }

        // 2. Open-slipstream turbulent wind roar (open waist windows, Ju 52 dorsal, hatches).
        if (_slipstreamGain > 1e-5)
        {
            if (++_slipGustCounter > 2100)
            {
                _slipGustCounter = 0;
                _slipGustTarget = 0.62 + 0.68 * ((NextUInt(ref _rng) & 0xFFu) * (1.0 / 255.0));
            }
            _slipGustLfo += 0.0024 * (_slipGustTarget - _slipGustLfo);

            double nL = NextNoise(ref _rng);
            double nR = NextNoise(ref _rng);
            _slipLpL += _slipstreamLpAlpha * (nL - _slipLpL);
            _slipHpL += 0.016 * (_slipLpL - _slipHpL);
            _slipLpR += _slipstreamLpAlpha * (nR - _slipLpR);
            _slipHpR += 0.016 * (_slipLpR - _slipHpR);
            _slipRumbleLp += 0.018 * (0.5 * (nL + nR) - _slipRumbleLp);

            double shearL = (_slipLpL - _slipHpL) * 0.78 + _slipRumbleLp * 0.42;
            double shearR = (_slipLpR - _slipHpR) * 0.78 + _slipRumbleLp * 0.42;
            double wGain = _slipstreamGain * _slipGustLfo;
            outL += shearL * wGain;
            outR += shearR * wGain;
        }

        // 3. Subtle hydraulic/electric powered turret motor hum scaled by |omega|.
        if (_motorGain > 1e-5)
        {
            _motorPhase = Wrap(_motorPhase + _motorStep);
            double hum = Sin(_motorPhase) * 0.58
                + Sin(2.0 * _motorPhase) * 0.27
                + Sin(3.0 * _motorPhase) * 0.11;
            double mNoise = NextNoise(ref _rng);
            _motorHissLp += 0.30 * (mNoise - _motorHissLp);
            _motorHissHp += 0.08 * (_motorHissLp - _motorHissHp);
            double hyd = (hum * 0.76 + (_motorHissLp - _motorHissHp) * 0.24) * _motorGain;
            outL += hyd * 0.96;
            outR += hyd * 1.04;
        }

        // 4. Diegetic gunner station one-shot mechanical & weapon cues.
        if (_activeVoiceCount > 0)
        {
            for (int i = 0; i < MaxCueVoices; i++)
            {
                ref CueVoice v = ref _voices[i];
                if (!v.Active)
                {
                    continue;
                }

                if (v.DelaySamples > 0)
                {
                    v.DelaySamples--;
                    continue;
                }

                if (--v.SamplesLeft <= 0)
                {
                    v.Active = false;
                    _activeVoiceCount = Math.Max(0, _activeVoiceCount - 1);
                    continue;
                }

                double sig = SynthesizeVoiceSample(ref v);
                outL += sig * v.PanL;
                outR += sig * v.PanR;
            }
        }

        left = (float)SpitfireAudioMath.SoftLimit(outL);
        right = (float)SpitfireAudioMath.SoftLimit(outR);
    }

    private ref CueVoice AllocateVoice()
    {
        for (int i = 0; i < MaxCueVoices; i++)
        {
            int idx = (_voiceCursor + i) % MaxCueVoices;
            if (!_voices[idx].Active)
            {
                _voiceCursor = (idx + 1) % MaxCueVoices;
                _voices[idx].Active = true;
                _activeVoiceCount++;
                return ref _voices[idx];
            }
        }

        int steal = _voiceCursor;
        _voiceCursor = (_voiceCursor + 1) % MaxCueVoices;
        _voices[steal].Active = true;
        return ref _voices[steal];
    }

    private static void ConfigureBreechShot(ref CueVoice v, double calMm, double jitter)
    {
        double clampedCal = Math.Clamp(double.IsFinite(calMm) && calMm > 1.0 ? calMm : 12.7, 6.5, 45.0);
        double u = Math.Clamp(Math.Log(clampedCal / 7.7) / Math.Log(37.0 / 7.7), 0.0, 1.0);
        double cT = Math.Clamp((clampedCal - 13.5) / 6.5, 0.0, 1.0);
        double cannonMix = cT * cT * (3.0 - 2.0 * cT);
        double hT = Math.Clamp((clampedCal - 21.0) / 14.0, 0.0, 1.0);
        double heavyCannon = hT * hT * (3.0 - 2.0 * hT);

        double startHz = (325.0 * Math.Pow(7.7 / clampedCal, 0.88)) * jitter;
        double endHz = (152.0 * Math.Pow(7.7 / clampedCal, 1.12)) * jitter;
        double boltHz = Math.Clamp((2300.0 * Math.Pow(7.7 / clampedCal, 0.72)) * jitter, 520.0, 2600.0);
        double thumpDecaySec = 0.010 + 0.036 * u * u + 0.036 * heavyCannon;
        double crackDecaySec = 0.011 + 0.038 * u + 0.046 * heavyCannon;
        double durSec = 0.058 + 0.140 * u * u + 0.145 * heavyCannon;

        double barkHiHz = Math.Clamp((3100.0 * Math.Pow(7.7 / clampedCal, 0.84)) * jitter, 760.0, 3600.0);
        double barkLoHz = Math.Clamp((580.0 * Math.Pow(7.7 / clampedCal, 1.02)) * jitter, 110.0, 680.0);
        double boomCutHz = Math.Clamp((410.0 * Math.Pow(7.7 / clampedCal, 0.72)) * jitter, 130.0, 460.0);

        v.SamplesLeft = (int)(durSec * SampleRate);
        v.Gain = 0.48 + 0.32 * u + 0.20 * cannonMix + 0.14 * heavyCannon;
        v.ToneStep1 = endHz * InvRate;
        v.ToneSpanStep1 = (startHz - endHz) * InvRate;
        v.ToneStep2 = boltHz * InvRate;
        v.PitchEnv = 1.0;
        v.PitchDecay = Math.Exp(-InvRate / (0.008 + 0.014 * u));
        v.ToneEnv1 = 0.32 + 0.34 * u + 0.24 * cannonMix + 0.14 * heavyCannon;
        v.ToneEnv2 = 0.36 * (1.0 - 0.65 * cannonMix);
        v.ToneDecay1 = Math.Exp(-InvRate / thumpDecaySec);
        v.ToneDecay2 = Math.Exp(-InvRate / 0.0065);
        v.BodyDrive = 1.55 + 0.80 * cannonMix;

        v.ShockGain = 0.14 + 0.28 * u + 0.40 * cannonMix + 0.32 * heavyCannon;
        v.ShockPosSec = 0.0012 + 0.0042 * u + 0.0050 * u * u;
        v.ShockDecayExp = 2.30 - 0.50 * cannonMix;

        v.NoiseEnv = 0.64 + 0.32 * u + 0.28 * cannonMix + 0.12 * heavyCannon;
        v.NoiseDecay = Math.Exp(-InvRate / crackDecaySec);
        v.NoiseCut = 1.0 - Math.Exp(-Math.Tau * barkHiHz * InvRate);
        v.NoiseHpCut = 1.0 - Math.Exp(-Math.Tau * barkLoHz * InvRate);

        v.BoomEnv = 0.08 + 0.22 * u + 0.52 * cannonMix + 0.42 * heavyCannon;
        v.BoomDecay = Math.Exp(-InvRate / (0.018 + 0.048 * cannonMix + 0.085 * heavyCannon));
        v.BoomCut = 1.0 - Math.Exp(-Math.Tau * boomCutHz * InvRate);
    }

    private static void ConfigureBrassClink(ref CueVoice v, double calMm, double jitter, uint seed)
    {
        double sizeScale = calMm > 15.0 ? 0.72 : (calMm > 8.5 ? 0.88 : 1.06);
        v.DelaySamples = (int)((0.022 + ((seed >> 8) & 0x3Fu) * (0.024 / 63.0)) * SampleRate);
        v.SecondaryDelaySamples = (int)(0.036 * SampleRate);
        v.SamplesLeft = (int)(0.090 * SampleRate);
        v.Gain = 0.14;
        v.ToneStep1 = 4450.0 * sizeScale * jitter * InvRate;
        v.ToneSpanStep1 = 0.0;
        v.ToneStep2 = 6680.0 * sizeScale * jitter * InvRate;
        v.PitchEnv = 0.0;
        v.PitchDecay = 1.0;
        v.ToneEnv1 = 0.65;
        v.ToneDecay1 = Math.Exp(-InvRate / 0.015);
        v.ToneEnv2 = 0.45;
        v.ToneDecay2 = Math.Exp(-InvRate / 0.011);
        v.NoiseEnv = 0.12;
        v.NoiseDecay = Math.Exp(-InvRate / 0.003);
        v.NoiseCut = 0.76;
    }

    private static double SynthesizeVoiceSample(ref CueVoice v)
    {
        int age = v.AgeSamples++;
        if (!v.SecondaryTriggered && v.SecondaryDelaySamples > 0 && age >= v.SecondaryDelaySamples)
        {
            v.SecondaryTriggered = true;
            if (v.Kind == GunnerAudioCue.BrassClink)
            {
                v.ToneEnv1 = Math.Max(v.ToneEnv1, 0.40);
                v.ToneEnv2 = Math.Max(v.ToneEnv2, 0.28);
            }
            else if (v.Kind == GunnerAudioCue.DrumReloadStart)
            {
                v.ToneEnv1 = Math.Max(v.ToneEnv1, 0.38);
                v.NoiseEnv = Math.Max(v.NoiseEnv, 0.24);
            }
            else if (v.Kind == GunnerAudioCue.DrumReloadComplete)
            {
                // Charging-handle rack and bolt slam home.
                v.ToneStep1 = 980.0 * InvRate;
                v.ToneSpanStep1 = 420.0 * InvRate;
                v.ToneStep2 = 2650.0 * InvRate;
                v.PitchEnv = 1.0;
                v.ToneEnv1 = 0.62;
                v.ToneEnv2 = 0.56;
                v.NoiseEnv = 0.44;
            }
        }

        double white = NextNoise(ref v.Rng);
        v.TonePhase1 = Wrap(v.TonePhase1 + v.ToneStep1 + v.ToneSpanStep1 * v.PitchEnv);
        v.TonePhase2 = Wrap(v.TonePhase2 + v.ToneStep2);
        v.PitchEnv *= v.PitchDecay;

        if (v.Kind == GunnerAudioCue.BreechShot)
        {
            double t = age * InvRate;
            double shock = 0.0;
            if (v.ShockGain > 0.0 && t < v.ShockPosSec * 5.0)
            {
                double rise = t < 0.00025 ? (t / 0.00025) : 1.0;
                double tau = t / Math.Max(1e-4, v.ShockPosSec);
                double pRaw = rise * (1.0 - tau) * Math.Exp(-v.ShockDecayExp * tau);
                double dcAlpha = 1.0 / (1.0 + Math.Tau * 24.0 * InvRate);
                double pHpf = dcAlpha * (v.ShockHpPrevY + pRaw - v.ShockHpPrevX);
                v.ShockHpPrevX = pRaw;
                v.ShockHpPrevY = pHpf;
                shock = Math.Tanh((pHpf + 0.30 * pHpf * pHpf) * 2.0) * v.ShockGain;
            }

            double bodyRaw = (Sin(v.TonePhase1) + 0.36 * Sin(2.0 * v.TonePhase1) + 0.14 * Sin(3.0 * v.TonePhase1)) * v.ToneEnv1;
            double drive = v.BodyDrive > 0.1 ? v.BodyDrive : 1.6;
            double body = Math.Tanh(bodyRaw * drive) * (1.0 / drive);
            double boltTone = Sin(v.TonePhase2) * v.ToneEnv2 * 0.35;
            v.ToneEnv1 *= v.ToneDecay1;
            v.ToneEnv2 *= v.ToneDecay2;

            v.NoiseLp += v.NoiseCut * (white - v.NoiseLp);
            v.NoiseLp2 += v.NoiseCut * (v.NoiseLp - v.NoiseLp2);
            double hpCut = v.NoiseHpCut > 0.0 ? v.NoiseHpCut : 0.045;
            v.NoiseHp += hpCut * (v.NoiseLp2 - v.NoiseHp);
            double bark = (v.NoiseLp2 - v.NoiseHp) * 2.2 * v.NoiseEnv;
            v.NoiseEnv *= v.NoiseDecay;

            v.BoomLp1 += v.BoomCut * (white - v.BoomLp1);
            v.BoomLp2 += v.BoomCut * (v.BoomLp1 - v.BoomLp2);
            double boom = v.BoomLp2 * 3.0 * v.BoomEnv;
            v.BoomEnv *= v.BoomDecay;

            double boltBurst = age < 220
                ? (white - v.NoiseLp2) * (1.0 - age * (1.0 / 220.0)) * 0.24
                : 0.0;

            return Math.Tanh((shock + body + bark + boom + boltTone + boltBurst) * 1.05) * v.Gain;
        }

        double t1 = Sin(v.TonePhase1) * v.ToneEnv1;
        double t2 = Sin(v.TonePhase2) * v.ToneEnv2;
        v.ToneEnv1 *= v.ToneDecay1;
        v.ToneEnv2 *= v.ToneDecay2;

        v.NoiseLp += v.NoiseCut * (white - v.NoiseLp);
        v.NoiseHp += 0.045 * (v.NoiseLp - v.NoiseHp);
        double noise = (v.NoiseLp - v.NoiseHp) * v.NoiseEnv;
        v.NoiseEnv *= v.NoiseDecay;

        return (t1 + t2 + noise) * v.Gain;
    }

    private static float[] BuildSineTable()
    {
        var table = new float[SineTableSize + 1];
        for (int i = 0; i < SineTableSize; i++)
        {
            table[i] = (float)Math.Sin(Math.Tau * i / SineTableSize);
        }
        table[SineTableSize] = 0.0f;
        return table;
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
