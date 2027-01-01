using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.Audio;

/// <summary>
/// Pure C# zero-allocation procedural WW2 anti-aircraft artillery acoustics synthesizer
/// (Spec 0164 / ADR-0069 Pillar 4). Synthesizes up to 32 simultaneous voices at 44.1 kHz:
/// <list type="bullet">
///   <item>Near/medium heavy AA airbursts (<c>d / 340 m/s</c> delay): sharp supersonic crack +
///         tight Friedlander pressure thump ("whoomp-CRACK!") scaled by caliber (<c>88</c> vs <c>128 mm</c>);</item>
///   <item>Fuselage shrapnel strikes: zero-delay interior metallic aluminum-skin pings bypassing
///         exterior canopy attenuation;</item>
///   <item>Distant ground heavy battery fire: deep muffled low-frequency rolling thumps;</item>
///   <item>Light/medium autocannon fire: distinct rhythmic hollow <c>37/40 mm</c> "pom-pom" vs
///         crisp <c>20 mm</c> snap and fast <c>.50 cal</c> burst crackle.</item>
/// </list>
/// </summary>
public sealed class AaaAudioSynth
{
    public const int Rate = 44_100;
    public const int MaxVoices = 32;
    public const double SpeedOfSoundMs = 340.0;
    public const double MaxAirburstAudibleM = 4_800.0;
    public const double MaxGroundMuzzleAudibleM = 6_500.0;
    public const double MaxLightGunAudibleM = 2_800.0;

    private const double InvRate = 1.0 / Rate;
    private const double TwoPoleScale = 1.0 / 0.64359425;

    private enum VoiceKind : byte
    {
        HeavyAirburst = 0,
        ShrapnelPing = 1,
        GroundHeavyMuzzle = 2,
        LightAutocannon = 3,
    }

    private struct Voice
    {
        public bool Active;
        public VoiceKind Kind;
        public double DelayRemainingSec;
        public double ElapsedSec;
        public double DurationSec;
        public double Gain;
        public double PanL;
        public double PanR;
        public bool BypassCanopy;

        // Heavy airburst / muzzle shock & crack parameters
        public double PositivePhaseSec;
        public double RiseSec;
        public double CrackTauSec;
        public double CrackWeight;
        public double BodyPhase;
        public double BodyFreqHi;
        public double BodyFreqLo;
        public double BodyDecaySec;
        public double LpAlpha;
        public double Lp1;
        public double Lp2;
        public double HpPrevX;
        public double HpPrevY;

        // Metallic shrapnel ping resonators (3 inharmonic aluminum panel modes)
        public double PingPhase1, PingPhase2, PingPhase3;
        public double PingFreq1, PingFreq2, PingFreq3;
        public double PingDecaySec;

        public uint NoiseState;
    }

    private readonly Voice[] _voices = new Voice[MaxVoices];
    private int _cursor;
    private int _activeCount;
    private uint _seed = 0xA4A0_0164u;

    private bool _canopyFilterActive;
    private double _canopyGain = 1.0;
    private double _canopyAlpha = 1.0;
    private double _canopyL1, _canopyL2;
    private double _canopyR1, _canopyR2;

    private static readonly double DcBlockAlpha = 1.0 / (1.0 + Math.Tau * 24.0 * InvRate);

    public bool IsActive => _activeCount > 0;
    public int ActiveVoiceCount => _activeCount;

    public void SetListenerContext(bool cockpitView, double canopyOpenFraction)
    {
        if (!cockpitView)
        {
            _canopyFilterActive = false;
            _canopyGain = 1.0;
            _canopyAlpha = 1.0;
            return;
        }

        double open = Math.Clamp(double.IsFinite(canopyOpenFraction) ? canopyOpenFraction : 0.0, 0.0, 1.0);
        if (open >= 0.99)
        {
            _canopyFilterActive = false;
            _canopyGain = 1.0;
            _canopyAlpha = 1.0;
            return;
        }

        double fc = 300.0 * Math.Pow(18_000.0 / 300.0, open);
        _canopyAlpha = OnePoleAlpha(fc * TwoPoleScale);
        _canopyGain = 0.74 + 0.26 * open;
        _canopyFilterActive = true;
    }

    public void Clear()
    {
        Array.Clear(_voices);
        _activeCount = 0;
        _canopyL1 = 0.0;
        _canopyL2 = 0.0;
        _canopyR1 = 0.0;
        _canopyR2 = 0.0;
    }

    /// <summary>Triggers a speed-of-sound delayed heavy flak airburst crack + thump (0 B alloc).</summary>
    public double TriggerAirburst(
        Vec3 relativePosFromListener,
        Vec3 listenerRightUnit,
        double caliberMm,
        bool isSelfDestruct = false)
    {
        double dist = relativePosFromListener.Length;
        double maxDist = isSelfDestruct ? 1_200.0 : MaxAirburstAudibleM;
        if (!double.IsFinite(dist) || dist > maxDist)
        {
            return -1.0;
        }

        double calScale = isSelfDestruct ? 0.35 : Math.Clamp(caliberMm / 88.0, 0.85, 1.55);
        double delaySec = Math.Clamp(dist / SpeedOfSoundMs, 0.0, 16.0);
        double atten = 1.0 / (1.0 + dist / (isSelfDestruct ? 55.0 : 125.0 * calScale));
        double gain = Math.Clamp((isSelfDestruct ? 0.55 : 1.38) * calScale * atten, 0.0, 1.85);
        if (gain < 0.008)
        {
            return -1.0;
        }

        ComputePan(relativePosFromListener, dist, listenerRightUnit, out double panL, out double panR);

        // Sharp supersonic crack inside 180 m, mellowing into a muffled dry airburst bark farther out.
        double nearCrack = Math.Exp(-dist / 160.0);
        double fc = Math.Clamp((isSelfDestruct ? 2800.0 : 2200.0) * Math.Exp(-dist / 680.0), 140.0, 2800.0);

        int slot = FindSlot();
        ref Voice v = ref _voices[slot];
        bool wasActive = v.Active;
        v = new Voice
        {
            Active = true,
            Kind = VoiceKind.HeavyAirburst,
            DelayRemainingSec = delaySec,
            ElapsedSec = 0.0,
            DurationSec = isSelfDestruct ? 0.32 : Math.Clamp(0.85 + 0.35 * calScale + dist / 4500.0, 0.85, 2.1),
            Gain = gain,
            PanL = panL,
            PanR = panR,
            BypassCanopy = false,
            PositivePhaseSec = isSelfDestruct ? 0.004 : (0.0085 * calScale),
            RiseSec = Math.Clamp(0.00018 + dist * 0.0000022, 0.00018, 0.008),
            CrackTauSec = isSelfDestruct ? 0.0045 : (0.0075 * calScale),
            CrackWeight = (isSelfDestruct ? 0.65 : 1.15) * (0.20 + 0.80 * nearCrack),
            BodyFreqHi = (isSelfDestruct ? 260.0 : 145.0) / Math.Sqrt(calScale),
            BodyFreqLo = (isSelfDestruct ? 95.0 : 48.0) / Math.Sqrt(calScale),
            BodyDecaySec = isSelfDestruct ? 0.018 : (0.048 * calScale),
            LpAlpha = OnePoleAlpha(fc * TwoPoleScale),
            NoiseState = NextSeed(),
        };
        if (!wasActive) _activeCount++;
        return delaySec;
    }

    /// <summary>
    /// Triggers dry staggered stressed-aluminum shrapnel punctures and dull hull thuds when flak
    /// fragments strike the player airframe — zero ringing bell chimes (Spec 0187, 0 B alloc).
    /// </summary>
    public void TriggerShrapnelPing(int fragmentCount, double normalizedDamage, double panHint = 0.0)
    {
        int pings = Math.Clamp(fragmentCount <= 0 ? 1 : fragmentCount, 1, 5);
        double baseGain = Math.Clamp(0.40 + normalizedDamage * 1.35, 0.30, 1.15);

        for (int i = 0; i < pings; i++)
        {
            uint s = NextSeed();
            double r1 = (s & 0xFFFFu) / 65535.0;
            double r2 = ((s >> 16) & 0xFFFFu) / 65535.0;
            double pan = Math.Clamp(panHint + (r1 - 0.5) * 0.72, -1.0, 1.0);
            double ang = (pan + 1.0) * (Math.PI * 0.25);

            int slot = FindSlot();
            ref Voice v = ref _voices[slot];
            bool wasActive = v.Active;
            v = new Voice
            {
                Active = true,
                Kind = VoiceKind.ShrapnelPing,
                DelayRemainingSec = i * (0.005 + r2 * 0.013),
                ElapsedSec = 0.0,
                DurationSec = 0.036 + r2 * 0.024,
                Gain = baseGain * (0.72 + 0.28 * r2),
                PanL = Math.Cos(ang),
                PanR = Math.Sin(ang),
                BypassCanopy = true, // Hull strikes puncture directly inside the airframe
                BodyFreqHi = 175.0 + r1 * 55.0,
                BodyFreqLo = 82.0 + r2 * 26.0,
                BodyDecaySec = 0.0075 + r2 * 0.0035,
                CrackTauSec = 0.0045 + r1 * 0.0038,
                LpAlpha = OnePoleAlpha((1650.0 + r1 * 650.0) * TwoPoleScale),
                NoiseState = s | 1u,
            };
            if (!wasActive) _activeCount++;
        }
    }

    /// <summary>Triggers a distant ground heavy AAA battery firing report (0 B alloc).</summary>
    public double TriggerGroundHeavyMuzzle(Vec3 relativePosFromListener, Vec3 listenerRightUnit, double caliberMm)
    {
        double dist = relativePosFromListener.Length;
        if (!double.IsFinite(dist) || dist > MaxGroundMuzzleAudibleM)
        {
            return -1.0;
        }

        double calScale = Math.Clamp(caliberMm / 88.0, 0.85, 1.5);
        double delaySec = Math.Clamp(dist / SpeedOfSoundMs, 0.0, 20.0);
        double atten = 1.0 / (1.0 + dist / (180.0 * calScale));
        double gain = Math.Clamp(0.95 * calScale * atten, 0.0, 1.25);
        if (gain < 0.008)
        {
            return -1.0;
        }

        ComputePan(relativePosFromListener, dist, listenerRightUnit, out double panL, out double panR);
        double fc = Math.Clamp(420.0 * Math.Exp(-dist / 1600.0), 65.0, 420.0);

        int slot = FindSlot();
        ref Voice v = ref _voices[slot];
        bool wasActive = v.Active;
        v = new Voice
        {
            Active = true,
            Kind = VoiceKind.GroundHeavyMuzzle,
            DelayRemainingSec = delaySec,
            ElapsedSec = 0.0,
            DurationSec = 0.55 + 0.25 * calScale,
            Gain = gain,
            PanL = panL,
            PanR = panR,
            BypassCanopy = false,
            PositivePhaseSec = 0.015 * calScale,
            RiseSec = Math.Clamp(0.001 + dist * 0.000004, 0.001, 0.015),
            BodyFreqHi = 105.0 / Math.Sqrt(calScale),
            BodyFreqLo = 42.0 / Math.Sqrt(calScale),
            BodyDecaySec = 0.085 * calScale,
            LpAlpha = OnePoleAlpha(fc * TwoPoleScale),
            NoiseState = NextSeed(),
        };
        if (!wasActive) _activeCount++;
        return delaySec;
    }

    /// <summary>Triggers a light/medium autocannon shot report (pom-pom 37/40 mm vs crisp 20 mm / .50 cal; 0 B alloc).</summary>
    public double TriggerLightGunFire(Vec3 relativePosFromListener, Vec3 listenerRightUnit, double caliberMm)
    {
        double dist = relativePosFromListener.Length;
        if (!double.IsFinite(dist) || dist > MaxLightGunAudibleM)
        {
            return -1.0;
        }

        bool isMedium = caliberMm >= 30.0;
        bool is20mm = caliberMm >= 18.0 && !isMedium;
        double delaySec = Math.Clamp(dist / SpeedOfSoundMs, 0.0, 9.0);
        double atten = 1.0 / (1.0 + dist / (isMedium ? 140.0 : is20mm ? 105.0 : 85.0));
        double gain = Math.Clamp((isMedium ? 0.72 : is20mm ? 0.52 : 0.38) * atten, 0.0, 0.95);
        if (gain < 0.010)
        {
            return -1.0;
        }

        ComputePan(relativePosFromListener, dist, listenerRightUnit, out double panL, out double panR);
        double fc = Math.Clamp((isMedium ? 950.0 : is20mm ? 1850.0 : 2400.0) * Math.Exp(-dist / 900.0), 160.0, 2400.0);

        int slot = FindSlot();
        ref Voice v = ref _voices[slot];
        bool wasActive = v.Active;
        v = new Voice
        {
            Active = true,
            Kind = VoiceKind.LightAutocannon,
            DelayRemainingSec = delaySec,
            ElapsedSec = 0.0,
            DurationSec = isMedium ? 0.24 : is20mm ? 0.14 : 0.09,
            Gain = gain,
            PanL = panL,
            PanR = panR,
            BypassCanopy = false,
            PositivePhaseSec = isMedium ? 0.0085 : is20mm ? 0.0042 : 0.0028,
            RiseSec = 0.00035,
            CrackTauSec = isMedium ? 0.012 : is20mm ? 0.0065 : 0.0045,
            CrackWeight = isMedium ? 0.45 : is20mm ? 0.78 : 0.90,
            BodyFreqHi = isMedium ? 185.0 : is20mm ? 290.0 : 380.0,
            BodyFreqLo = isMedium ? 88.0 : is20mm ? 135.0 : 180.0,
            BodyDecaySec = isMedium ? 0.045 : is20mm ? 0.020 : 0.012,
            LpAlpha = OnePoleAlpha(fc * TwoPoleScale),
            NoiseState = NextSeed(),
        };
        if (!wasActive) _activeCount++;
        return delaySec;
    }

    public void Next(out float left, out float right)
    {
        if (_activeCount <= 0)
        {
            left = 0.0f;
            right = 0.0f;
            return;
        }

        double extL = 0.0;
        double extR = 0.0;
        double intL = 0.0;
        double intR = 0.0;
        int active = 0;

        for (int i = 0; i < MaxVoices; i++)
        {
            ref Voice v = ref _voices[i];
            if (!v.Active) continue;

            if (v.DelayRemainingSec > 0.0)
            {
                v.DelayRemainingSec -= InvRate;
                active++;
                continue;
            }

            double t = v.ElapsedSec;
            if (t >= v.DurationSec)
            {
                v.Active = false;
                continue;
            }

            v.ElapsedSec += InvRate;
            active++;

            double sample = EvaluateVoiceSample(ref v, t);
            double sL = sample * v.Gain * v.PanL;
            double sR = sample * v.Gain * v.PanR;
            if (v.BypassCanopy)
            {
                intL += sL;
                intR += sR;
            }
            else
            {
                extL += sL;
                extR += sR;
            }
        }

        _activeCount = active;

        if (_canopyFilterActive)
        {
            _canopyL1 += _canopyAlpha * (extL - _canopyL1);
            _canopyL2 += _canopyAlpha * (_canopyL1 - _canopyL2);
            _canopyR1 += _canopyAlpha * (extR - _canopyR1);
            _canopyR2 += _canopyAlpha * (_canopyR1 - _canopyR2);
            extL = _canopyL2 * _canopyGain;
            extR = _canopyR2 * _canopyGain;
        }

        left = (float)Math.Tanh((extL + intL) * 0.92);
        right = (float)Math.Tanh((extR + intR) * 0.92);
    }

    private static double EvaluateVoiceSample(ref Voice v, double t)
    {
        double white = NextNoise(ref v.NoiseState);

        switch (v.Kind)
        {
            case VoiceKind.ShrapnelPing:
            {
                // Dry broadband stressed-aluminum skin puncture + heavily damped dull hull thwack (ZERO bell ring!).
                v.Lp1 += v.LpAlpha * (white - v.Lp1);
                v.Lp2 += v.LpAlpha * (v.Lp1 - v.Lp2);
                double hp = DcBlockAlpha * (v.HpPrevY + v.Lp2 - v.HpPrevX);
                v.HpPrevX = v.Lp2;
                v.HpPrevY = hp;
                double tear = hp * 2.1 * Math.Exp(-t / v.CrackTauSec);

                double freq = v.BodyFreqLo + (v.BodyFreqHi - v.BodyFreqLo) * Math.Exp(-t * 165.0);
                v.BodyPhase += Math.Tau * freq * InvRate;
                double thwack = Math.Sin(v.BodyPhase) * Math.Exp(-t / v.BodyDecaySec) * 0.42;
                return Math.Tanh((tear + thwack) * 1.45) * 0.85;
            }

            case VoiceKind.GroundHeavyMuzzle:
            {
                double p = EvaluateFriedlander(t, v.RiseSec, v.PositivePhaseSec, 1.8);
                double freq = v.BodyFreqLo + (v.BodyFreqHi - v.BodyFreqLo) * Math.Exp(-t * 14.0);
                v.BodyPhase += Math.Tau * freq * InvRate;
                double body = Math.Sin(v.BodyPhase) * Math.Exp(-t / v.BodyDecaySec) * 0.55;
                v.Lp1 += v.LpAlpha * (white - v.Lp1);
                v.Lp2 += v.LpAlpha * (v.Lp1 - v.Lp2);
                double tail = v.Lp2 * Math.Exp(-t / (v.DurationSec * 0.38)) * 0.85;
                return Math.Tanh((p * 0.85 + body + tail) * 1.4);
            }

            case VoiceKind.LightAutocannon:
            {
                double p = EvaluateFriedlander(t, v.RiseSec, v.PositivePhaseSec, 2.2);
                double freq = v.BodyFreqLo + (v.BodyFreqHi - v.BodyFreqLo) * Math.Exp(-t * 28.0);
                v.BodyPhase += Math.Tau * freq * InvRate;
                double body = Math.Sin(v.BodyPhase) * Math.Exp(-t / v.BodyDecaySec) * 0.52;
                v.Lp1 += v.LpAlpha * (white - v.Lp1);
                v.Lp2 += v.LpAlpha * (v.Lp1 - v.Lp2);
                double crack = v.Lp2 * Math.Exp(-t / v.CrackTauSec) * v.CrackWeight;
                return Math.Tanh((p * 0.8 + body + crack) * 1.5);
            }

            default: // HeavyAirburst
            {
                double pRaw = EvaluateFriedlander(t, v.RiseSec, v.PositivePhaseSec, 2.1);
                double pHpf = DcBlockAlpha * (v.HpPrevY + pRaw - v.HpPrevX);
                v.HpPrevX = pRaw;
                v.HpPrevY = pHpf;
                double shock = Math.Tanh((pHpf + 0.25 * pHpf * pHpf) * 1.85);

                double freq = v.BodyFreqLo + (v.BodyFreqHi - v.BodyFreqLo) * Math.Exp(-t * 20.0);
                v.BodyPhase += Math.Tau * freq * InvRate;
                double body = (Math.Sin(v.BodyPhase) + 0.3 * Math.Sin(2.0 * v.BodyPhase))
                    * Math.Exp(-t / v.BodyDecaySec) * 0.45;

                v.Lp1 += v.LpAlpha * (white - v.Lp1);
                v.Lp2 += v.LpAlpha * (v.Lp1 - v.Lp2);
                double crack = v.Lp2 * Math.Exp(-t / v.CrackTauSec) * v.CrackWeight;
                double tail = v.Lp2 * (1.0 - Math.Exp(-t / 0.025)) * Math.Exp(-t / (v.DurationSec * 0.34)) * 0.48;
                return shock + body + crack + tail;
            }
        }
    }

    private static void ComputePan(Vec3 rel, double dist, Vec3 rightUnit, out double panL, out double panR)
    {
        double pan = dist > 1e-3 ? Math.Clamp((rel / dist).Dot(rightUnit), -1.0, 1.0) : 0.0;
        double ang = (pan + 1.0) * (Math.PI * 0.25);
        panL = Math.Cos(ang);
        panR = Math.Sin(ang);
    }

    private static double EvaluateFriedlander(double t, double tRise, double tPlus, double b)
    {
        if (t <= 0.0) return 0.0;
        double u = t / tPlus;
        if (u > 7.5) return 0.0;
        return (1.0 - Math.Exp(-t / tRise)) * (1.0 - u) * Math.Exp(-b * u);
    }

    private static double OnePoleAlpha(double hz)
    {
        double f = double.IsFinite(hz) ? Math.Clamp(hz, 10.0, Rate * 0.45) : 1000.0;
        return 1.0 - Math.Exp(-Math.Tau * f * InvRate);
    }

    private int FindSlot()
    {
        for (int i = 0; i < MaxVoices; i++)
        {
            if (!_voices[i].Active) return i;
        }

        int idx = _cursor;
        _cursor = (_cursor + 1) % MaxVoices;
        return idx;
    }

    private uint NextSeed()
    {
        uint x = _seed;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _seed = x;
        return x | 1u;
    }

    private static double NextNoise(ref uint state)
    {
        uint x = state;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        state = x;
        return (x & 0x00FF_FFFFu) * (2.0 / 16777216.0) - 1.0;
    }
}
