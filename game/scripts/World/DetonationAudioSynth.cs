using System;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Pure C# procedural bomb/rocket/drop-tank detonation audio synthesizer (specs 0057, 0059).
/// Synthesizes up to 32 simultaneous blasts using a shock-first physical model:
/// 1) Hopkinson–Cranz / Kinney–Graham modified Friedlander blast pressure wave with
///    sub-millisecond shock front, negative rarefaction phase, secondary fireball implosion,
///    and early ground/Mach-stem reflections passed through DC-blocking + asymmetric
///    air-steepening saturation and a phase-aligned chest/body thump;
/// 2) ultra-brief, distance-attenuated supersonic N-wave air snap (never sustained white hiss);
/// 3) cascaded 4-pole (-24 dB/oct) rolling atmospheric thunder with ISO 9613-1 distance &amp;
///    time-sweeping cutoff, turbulent refraction modulation, and stereo decorrelation;
/// 4) distinct medium/warhead signatures (water hydro-thump/surge/rain-down, urban rubble,
///    buried seismic heave, fuel deflagration whoomp, discrete thermite sparks, kinetic thud);
/// 5) physical 2-pole cockpit canopy low-pass barrier and soft master limiting.
/// Zero managed allocations per sample or event.
/// </summary>
public sealed class DetonationAudioSynth
{
    public const int Rate = 44_100;
    public const int MaxVoices = 32;
    public const double MaxAudibleDistanceM = 12_000.0;
    public const double SpeedOfSoundMs = 343.0;

    private const double InvRate = 1.0 / Rate;
    private const double Nyquist = Rate * 0.5;
    private const double TwoPoleScale = 1.0 / 0.64359425; // sqrt(sqrt(2) - 1) -> -3 dB at fc
    private const double FourPoleScale = 1.0 / 0.43497942; // sqrt(2^(1/4) - 1) -> -3 dB at fc

    private struct Voice
    {
        public bool Active;
        public double DelayRemainingSec;
        public double ElapsedSec;
        public double DurationSec;
        public double Gain;
        public double Pan; // -1 left .. +1 right
        public double PanL;
        public double PanR;
        public double StereoWidth;
        public double CubeRootYield;
        public double DistanceM;
        public double DistanceFrac; // 0 close .. 1 far

        // Friedlander shock & reflection parameters
        public double PositivePhaseSec;
        public double RiseSec;
        public double DecayB;
        public double Drive;
        public double ImplosionDelaySec;
        public double Refl1DelaySec;
        public double Refl2DelaySec;
        public double HpPrevX;
        public double HpPrevY;

        // Fast-attack body/chest resonance
        public double BodyPhase;
        public double BodyFreqHi;
        public double BodyFreqLo;
        public double BodyDecaySec;

        // Brief close-range air snap (2-pole LP + 1-pole HP)
        public double CrackTauSec;
        public double CrackWeight;
        public double CrackLpAlpha;
        public double CrackLp1;
        public double CrackLp2;
        public double CrackHpPrevX;
        public double CrackHpPrevY;

        // 4-pole (-24 dB/oct) stereo rolling atmospheric thunder
        public double FcStartHz;
        public double FcEndHz;
        public double FcSweepTauSec;
        public double TailDecayRate;
        public double ModFreq1;
        public double ModFreq2;
        public double ModPhase1;
        public double ModPhase2;
        public double ModDepth;
        public double LpL0, LpL1, LpL2, LpL3;
        public double LpR0, LpR1, LpR2, LpR3;

        // Medium/warhead secondary states
        public double BubbleDelaySec;
        public double BubblePhase;
        public double RainLp1, RainLp2, RainHpPrevX, RainHpPrevY;
        public double SurgeLp1, SurgeLp2;
        public double SparkEnv;
        public double SparkPhase;
        public double SparkFreqHz;
        public double RubbleEnv;
        public double RubbleLp1, RubbleLp2;
        public int LastWindowIdx;

        public ImpactMediumKind Medium;
        public WarheadClass Warhead;
        public bool IsBuried;
        public bool IsKinetic;
        public bool IsFuel;
        public uint NoiseStateL;
        public uint NoiseStateR;
    }

    private readonly Voice[] _voices = new Voice[MaxVoices];
    private int _cursor;
    private int _activeCount;
    private uint _seed = 0x91D0_57B0u;

    // Master cockpit canopy low-pass filter state (2-pole per channel).
    private bool _canopyFilterActive;
    private double _canopyGain = 1.0;
    private double _canopyAlpha = 1.0;
    private double _canopyL1, _canopyL2;
    private double _canopyR1, _canopyR2;

    // Cached constant filter alphas at 44.1 kHz
    private static readonly double DcBlockAlpha = 1.0 / (1.0 + Math.Tau * 22.0 * InvRate);
    private static readonly double CrackHpAlpha = 1.0 / (1.0 + Math.Tau * 240.0 * InvRate);
    private static readonly double RainHpAlpha = 1.0 / (1.0 + Math.Tau * 280.0 * InvRate);
    private static readonly double RainLpAlpha = OnePoleAlpha(720.0 * TwoPoleScale);
    private static readonly double SurgeLpHiAlpha = OnePoleAlpha(390.0);
    private static readonly double SurgeLpLoAlpha = OnePoleAlpha(135.0);
    private static readonly double RubbleLpAlpha = OnePoleAlpha(520.0 * TwoPoleScale);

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

        double fcCanopy = 260.0 * Math.Pow(18_000.0 / 260.0, open);
        _canopyAlpha = OnePoleAlpha(fcCanopy * TwoPoleScale);
        _canopyGain = 0.72 + 0.28 * open;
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

    /// <summary>
    /// Enqueues one detonation or impact sound with physical <c>d / 343 m/s</c> propagation delay.
    /// Returns the scheduled delay in seconds (or <c>-1</c> if culled beyond audible range).
    /// </summary>
    public double Trigger(
        in DetonationEvent evt,
        in DetonationFxProfile profile,
        Vec3 relativePosFromListener,
        Vec3 listenerRightUnit)
    {
        double dist = relativePosFromListener.Length;
        if (!double.IsFinite(dist) || dist > MaxAudibleDistanceM)
        {
            return -1.0;
        }

        double c = Math.Max(0.7, profile.CubeRootYield);
        bool isKinetic = evt.EventKind == DetonationEventKind.KineticImpact;
        bool isFuel = evt.EventKind == DetonationEventKind.FuelDeflagration
            || evt.Warhead == WarheadClass.IncendiaryOil;
        bool isThermite = evt.Warhead == WarheadClass.IncendiaryThermite;
        bool isWater = evt.Medium == ImpactMediumKind.Water;
        bool isBuried = evt.IsBuriedOrInterior && !isWater;
        if (isKinetic && dist > 1500.0)
        {
            return -1.0;
        }

        double delaySec = Math.Clamp(dist / SpeedOfSoundMs, 0.0, 30.0);
        double distNorm = Math.Clamp(dist / MaxAudibleDistanceM, 0.0, 1.0);
        double sqrtDist = Math.Sqrt(distNorm);
        double atten = 1.0 / (1.0 + dist / (140.0 + 48.0 * c));
        double baseGain = Math.Clamp((isKinetic ? 0.34 : 1.48) * (0.50 + 0.14 * c) * atten, 0.0, 2.10);
        if (baseGain < 0.006)
        {
            return -1.0;
        }

        double pan = dist > 1e-3
            ? Math.Clamp((relativePosFromListener / dist).Dot(listenerRightUnit), -1.0, 1.0)
            : 0.0;
        double ang = (pan + 1.0) * (Math.PI * 0.25);

        uint seedL = NextSeed();
        uint seedR = NextSeed();
        double rand1 = (seedL & 0xFFFFu) / 65535.0;
        double rand2 = (seedR & 0xFFFFu) / 65535.0;

        // Hopkinson-Cranz / Kinney-Graham positive-phase duration and distance-broadened rise.
        double tPlus = Math.Clamp(
            (0.0045 + 0.0038 * c) * (1.0 + 0.25 * Math.Pow(Math.Max(dist, 1.0) / 300.0, 0.45)),
            0.0065,
            0.095);
        double tRise = Math.Clamp(0.00018 + 0.0000016 * dist + 0.00005 * c, 0.00018, 0.011);
        if (isBuried) tRise *= 8.0;
        else if (isWater) tRise *= 1.8;

        double decayB = Math.Clamp(2.15 - 1.25 * sqrtDist, 0.85, 2.15);
        double drive = Math.Clamp(1.65 + 0.16 * c - 0.55 * sqrtDist, 1.05, 2.60);

        double crackDist = Math.Exp(-dist / 520.0);
        double crackFc = Math.Clamp(3400.0 * Math.Exp(-dist / 580.0), 280.0, 3400.0);
        double crackWeight = (isBuried || isFuel || isKinetic || isThermite)
            ? 0.0
            : (isWater ? 0.12 : (evt.Medium is ImpactMediumKind.UrbanStructure or ImpactMediumKind.ConcreteTarmac ? 0.78 : 0.62))
                * crackDist;

        double fcStart = Math.Clamp((720.0 / Math.Pow(c, 0.28)) * Math.Exp(-dist / 1350.0), 90.0, 720.0);
        double fcEnd = Math.Clamp(115.0 / Math.Pow(c, 0.25) * (1.0 - 0.35 * sqrtDist), 48.0, 115.0);
        if (isBuried)
        {
            fcStart *= 0.36;
            fcEnd = Math.Min(fcEnd, 72.0);
        }
        else if (isFuel)
        {
            fcStart = Math.Clamp(440.0 * Math.Exp(-dist / 1500.0), 110.0, 440.0);
            fcEnd = Math.Clamp(140.0 * (1.0 - 0.30 * sqrtDist), 62.0, 140.0);
        }
        else if (isThermite)
        {
            fcStart = Math.Clamp(320.0 * Math.Exp(-dist / 1400.0), 100.0, 320.0);
            fcEnd = 110.0;
        }
        else if (isKinetic)
        {
            fcStart = Math.Clamp(220.0 * Math.Exp(-dist / 900.0), 80.0, 220.0);
            fcEnd = 70.0;
        }

        double durationSec = isKinetic
            ? 0.50
            : isFuel
                ? Math.Clamp(2.6 + 0.35 * c, 2.2, 5.2)
                : isWater
                    ? Math.Clamp(2.8 + 0.42 * c, 2.5, 5.6)
                    : Math.Clamp(1.8 + 0.40 * c + 0.8 * sqrtDist, 1.6, 6.2);

        double tailDecay = evt.Medium switch
        {
            ImpactMediumKind.Water => 2.1,
            ImpactMediumKind.UrbanStructure => 2.0,
            _ => 2.75,
        };

        int slot = FindSlot();
        ref Voice v = ref _voices[slot];
        bool wasActive = v.Active;
        v = new Voice
        {
            Active = true,
            DelayRemainingSec = delaySec,
            ElapsedSec = 0.0,
            DurationSec = durationSec,
            Gain = baseGain,
            Pan = pan,
            PanL = Math.Cos(ang),
            PanR = Math.Sin(ang),
            StereoWidth = 1.0 - 0.85 * Math.Abs(pan),
            CubeRootYield = c,
            DistanceM = dist,
            DistanceFrac = distNorm,

            PositivePhaseSec = isKinetic ? 0.014 : tPlus,
            RiseSec = isKinetic ? 0.002 : tRise,
            DecayB = decayB,
            Drive = drive,
            ImplosionDelaySec = 2.15 * tPlus,
            Refl1DelaySec = 0.018 + 0.003 * c + rand1 * 0.014,
            Refl2DelaySec = 0.048 + 0.006 * c + rand2 * 0.032,

            BodyFreqHi = Math.Clamp(165.0 / Math.Pow(c, 0.38), 52.0, 165.0),
            BodyFreqLo = Math.Clamp(56.0 / Math.Pow(c, 0.40), 24.0, 62.0),
            BodyDecaySec = isBuried ? (0.068 + 0.018 * c) : (0.030 + 0.008 * c),

            CrackTauSec = 0.0065 + 0.0020 * c,
            CrackWeight = crackWeight,
            CrackLpAlpha = OnePoleAlpha(crackFc * TwoPoleScale),

            FcStartHz = fcStart,
            FcEndHz = fcEnd,
            FcSweepTauSec = 0.095 + 0.028 * c,
            TailDecayRate = tailDecay,
            ModFreq1 = 2.2 + 1.6 * rand1,
            ModFreq2 = 4.7 + 2.4 * rand2,
            ModPhase1 = rand1 * Math.Tau,
            ModPhase2 = rand2 * Math.Tau,
            ModDepth = isFuel ? 0.28 : (0.18 + 0.32 * sqrtDist),

            BubbleDelaySec = 0.11 + 0.02 * c,
            SparkFreqHz = 1500.0,
            LastWindowIdx = -1,

            Medium = evt.Medium,
            Warhead = evt.Warhead,
            IsBuried = isBuried,
            IsKinetic = isKinetic,
            IsFuel = isFuel,
            NoiseStateL = seedL,
            NoiseStateR = seedR,
        };
        if (!wasActive)
        {
            _activeCount++;
        }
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

        double sumL = 0.0;
        double sumR = 0.0;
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

            double norm = t / v.DurationSec;
            double whiteL = NextNoise(ref v.NoiseStateL);
            double whiteR = NextNoise(ref v.NoiseStateR);

            double fc = v.FcEndHz + (v.FcStartHz - v.FcEndHz) * Math.Exp(-t / v.FcSweepTauSec);
            double lpAlpha = OnePoleAlpha(fc * FourPoleScale);
            double bwGain = Math.Min(6.8, Math.Sqrt(Nyquist / Math.Max(fc, 45.0)) * 0.30);
            double rumbleL = StepFourPole(whiteL, lpAlpha, ref v.LpL0, ref v.LpL1, ref v.LpL2, ref v.LpL3) * bwGain;
            double rumbleR = StepFourPole(whiteR, lpAlpha, ref v.LpR0, ref v.LpR1, ref v.LpR2, ref v.LpR3) * bwGain;

            double monoCore;
            double tailScaleL;
            double tailScaleR;

            if (v.IsKinetic)
            {
                double thud = EvaluateFriedlander(t, v.RiseSec, v.PositivePhaseSec, 2.0);
                double kEnv = Math.Exp(-t * 9.5);
                monoCore = thud * 0.72;
                tailScaleL = rumbleL * kEnv * 0.55;
                tailScaleR = rumbleR * kEnv * 0.55;
            }
            else if (v.Warhead == WarheadClass.IncendiaryThermite)
            {
                double popEnv = Math.Exp(-t / 0.015);
                double pop = EvaluateFriedlander(t, 0.0025, 0.018, 2.0) * 0.42;
                // Discrete sparse metallic spark pops instead of continuous broadband static.
                if (t < 2.4 && Math.Abs(whiteL) > 0.985 && v.SparkEnv < 0.05)
                {
                    v.SparkEnv = 0.24 * Math.Exp(-norm * 2.2) * (1.0 - v.DistanceFrac * 0.85);
                    v.SparkFreqHz = 1100.0 + (whiteR * 0.5 + 0.5) * 900.0;
                    v.SparkPhase = 0.0;
                }
                v.SparkPhase += Math.Tau * v.SparkFreqHz * InvRate;
                double spark = Math.Sin(v.SparkPhase) * v.SparkEnv;
                v.SparkEnv *= 0.992;

                double thermalEnv = (1.0 - Math.Exp(-t / 0.06)) * Math.Exp(-norm * 2.4);
                monoCore = pop * popEnv + spark;
                tailScaleL = rumbleL * thermalEnv * 0.48;
                tailScaleR = rumbleR * thermalEnv * 0.48;
            }
            else if (v.IsFuel)
            {
                // Low-overpressure hydrocarbon deflagration: slow subsonic "whoomp" + turbulent roar.
                double whoompAtk = 1.0 - Math.Exp(-t / 0.095);
                double whoompEnv = whoompAtk * Math.Exp(-t / (0.34 + 0.08 * v.CubeRootYield));
                double wFreq = 42.0 + 58.0 * Math.Exp(-t * 4.5);
                v.BodyPhase += Math.Tau * wFreq * InvRate;
                double whoomp = (Math.Sin(v.BodyPhase) + 0.35 * Math.Sin(2.0 * v.BodyPhase)) * whoompEnv * 0.62;

                double flutter = 1.0 + 0.28 * Math.Sin(Math.Tau * (4.6 + v.ModFreq1 * 0.7) * t + v.ModPhase1);
                double flameEnv = (1.0 - Math.Exp(-t / 0.14)) * Math.Exp(-norm * 2.2) * flutter;
                monoCore = whoomp;
                tailScaleL = rumbleL * flameEnv * 0.82;
                tailScaleR = rumbleR * flameEnv * 0.82;
            }
            else
            {
                // Stage 1: Dominant Friedlander blast shock + secondary fireball implosion + early reflections.
                double p0 = EvaluateFriedlander(t, v.RiseSec, v.PositivePhaseSec, v.DecayB);
                double pImp = 0.34 * EvaluateFriedlander(
                    t - v.ImplosionDelaySec, v.RiseSec * 2.5, v.PositivePhaseSec * 1.15, v.DecayB * 0.85);
                double pRef1 = 0.30 * EvaluateFriedlander(
                    t - v.Refl1DelaySec, v.RiseSec * 3.0, v.PositivePhaseSec * 1.10, v.DecayB * 0.90);
                double pRef2 = 0.18 * EvaluateFriedlander(
                    t - v.Refl2DelaySec, v.RiseSec * 4.5, v.PositivePhaseSec * 1.25, v.DecayB * 0.80);
                double pRaw = p0 + pImp + pRef1 + pRef2;

                // 22 Hz DC blocker preserves sharp shock asymmetry while removing subsonic offset.
                double pHpf = DcBlockAlpha * (v.HpPrevY + pRaw - v.HpPrevX);
                v.HpPrevX = pRaw;
                v.HpPrevY = pHpf;

                // Asymmetric nonlinear air-steepening generates audible 40-300 Hz punch harmonics.
                double pShaped = Math.Tanh((pHpf + 0.22 * pHpf * pHpf) * v.Drive);

                // Fast-attack phase-aligned body/chest slam (tight decay avoids sine-drum ringing).
                double instFreq = v.BodyFreqLo + (v.BodyFreqHi - v.BodyFreqLo) * Math.Exp(-t * 18.0);
                v.BodyPhase += Math.Tau * instFreq * InvRate;
                double bodyEnv = (1.0 - Math.Exp(-t / 0.0009)) * Math.Exp(-t / v.BodyDecaySec);
                double bodyGain = v.IsBuried ? 0.78 : (v.Medium == ImpactMediumKind.Water ? 0.52 : 0.34);
                double body = (Math.Sin(v.BodyPhase) + 0.32 * Math.Sin(2.0 * v.BodyPhase)) * bodyEnv * bodyGain;

                // Stage 2: Ultra-brief distance-limited supersonic N-wave air snap (zero sustained hiss).
                double crack = 0.0;
                if (v.CrackWeight > 0.0 && t < v.CrackTauSec * 7.0)
                {
                    v.CrackLp1 += v.CrackLpAlpha * (whiteL - v.CrackLp1);
                    v.CrackLp2 += v.CrackLpAlpha * (v.CrackLp1 - v.CrackLp2);
                    double cHp = CrackHpAlpha * (v.CrackHpPrevY + v.CrackLp2 - v.CrackHpPrevX);
                    v.CrackHpPrevX = v.CrackLp2;
                    v.CrackHpPrevY = cHp;
                    crack = cHp * Math.Exp(-t / v.CrackTauSec) * v.CrackWeight;
                }

                // Stage 3: 4-pole (-24 dB/oct) rolling atmospheric thunder tucked behind shock front.
                double mod = 1.0 + v.ModDepth * (
                    0.55 * Math.Sin(Math.Tau * v.ModFreq1 * t + v.ModPhase1)
                    + 0.45 * Math.Sin(Math.Tau * v.ModFreq2 * t + v.ModPhase2));
                double rumbleEnv = (1.0 - Math.Exp(-t / (0.045 + 0.012 * v.CubeRootYield)))
                    * Math.Exp(-norm * v.TailDecayRate) * mod;
                double rWeight = v.IsBuried ? 0.56 : 0.68;
                tailScaleL = rumbleL * rumbleEnv * rWeight;
                tailScaleR = rumbleR * rumbleEnv * rWeight;

                // Stage 4: Medium-specific physical signatures.
                double mediumExtra = 0.0;
                if (v.Medium == ImpactMediumKind.Water)
                {
                    double tBub = t - v.BubbleDelaySec;
                    if (tBub > 0.0 && tBub < 0.75)
                    {
                        double bFreq = 52.0 + 48.0 * Math.Exp(-tBub * 10.0);
                        v.BubblePhase += Math.Tau * bFreq * InvRate;
                        double bEnv = (1.0 - Math.Exp(-tBub / 0.010)) * Math.Exp(-tBub / 0.14);
                        mediumExtra += Math.Sin(v.BubblePhase) * bEnv * 0.46;
                    }
                    // Aerated water column surge (135-390 Hz band).
                    v.SurgeLp1 += SurgeLpHiAlpha * (whiteR - v.SurgeLp1);
                    v.SurgeLp2 += SurgeLpLoAlpha * (whiteR - v.SurgeLp2);
                    double surgeEnv = (1.0 - Math.Exp(-t / 0.14)) * Math.Exp(-norm * 1.9);
                    mediumExtra += (v.SurgeLp1 - v.SurgeLp2) * surgeEnv * 1.20;

                    // Delayed rain-down cascade strictly band-limited (280-920 Hz, never harsh hiss).
                    if (t > 0.55)
                    {
                        double tRain = t - 0.55;
                        v.RainLp1 += RainLpAlpha * (whiteL - v.RainLp1);
                        v.RainLp2 += RainLpAlpha * (v.RainLp1 - v.RainLp2);
                        double rHp = RainHpAlpha * (v.RainHpPrevY + v.RainLp2 - v.RainHpPrevX);
                        v.RainHpPrevX = v.RainLp2;
                        v.RainHpPrevY = rHp;
                        double rainEnv = (1.0 - Math.Exp(-tRain / 0.35)) * Math.Exp(-tRain / 1.45)
                            * (1.0 - v.DistanceFrac * 0.75);
                        mediumExtra += rHp * rainEnv * 0.28;
                    }
                }
                else if (v.Medium == ImpactMediumKind.UrbanStructure && t > 0.12 && t < 1.65)
                {
                    // Sparse discrete masonry/rubble crunch bursts (180-520 Hz).
                    int wIdx = (int)(t * 28.0); // ~35.7 ms windows
                    if (wIdx != v.LastWindowIdx)
                    {
                        v.LastWindowIdx = wIdx;
                        uint h = (uint)wIdx * 0x9E37_79B9u ^ v.NoiseStateL;
                        h ^= h >> 15;
                        h *= 0x2C1B_3C6Du;
                        if ((h & 7u) == 0u)
                        {
                            v.RubbleEnv = 0.28 * Math.Exp(-(t - 0.12) * 1.3);
                        }
                    }
                    v.RubbleLp1 += RubbleLpAlpha * (whiteL - v.RubbleLp1);
                    v.RubbleLp2 += RubbleLpAlpha * (v.RubbleLp1 - v.RubbleLp2);
                    mediumExtra += v.RubbleLp2 * v.RubbleEnv * 2.2;
                    v.RubbleEnv *= 0.9985;
                }

                monoCore = pShaped * 1.05 + body + crack + mediumExtra;
            }

            // Keep shock & extreme-pan sources sharply localized while letting centered thunder bloom wide.
            double rMono = 0.5 * (tailScaleL + tailScaleR);
            double rL = rMono + (tailScaleL - rMono) * v.StereoWidth;
            double rR = rMono + (tailScaleR - rMono) * v.StereoWidth;

            double voiceGain = v.Gain;
            sumL += (monoCore + rL) * voiceGain * v.PanL;
            sumR += (monoCore + rR) * voiceGain * v.PanR;
        }

        _activeCount = active;

        // Physical cockpit canopy 2-pole low-pass barrier (blocks crack/HF, transmits low shock thump).
        if (_canopyFilterActive)
        {
            _canopyL1 += _canopyAlpha * (sumL - _canopyL1);
            _canopyL2 += _canopyAlpha * (_canopyL1 - _canopyL2);
            _canopyR1 += _canopyAlpha * (sumR - _canopyR1);
            _canopyR2 += _canopyAlpha * (_canopyR1 - _canopyR2);
            sumL = _canopyL2 * _canopyGain;
            sumR = _canopyR2 * _canopyGain;
        }

        // Smooth master soft-limiter prevents digital clipping during heavy 12-bomb sticks.
        left = (float)Math.Tanh(sumL * 0.95);
        right = (float)Math.Tanh(sumR * 0.95);
    }

    private static double EvaluateFriedlander(double t, double tRise, double tPlus, double b)
    {
        if (t <= 0.0) return 0.0;
        double u = t / tPlus;
        if (u > 7.5) return 0.0;
        double rise = 1.0 - Math.Exp(-t / tRise);
        return rise * (1.0 - u) * Math.Exp(-b * u);
    }

    private static double OnePoleAlpha(double hz)
    {
        double f = double.IsFinite(hz) ? Math.Clamp(hz, 10.0, Rate * 0.45) : 1000.0;
        return 1.0 - Math.Exp(-Math.Tau * f * InvRate);
    }

    private static double StepFourPole(
        double x, double alpha, ref double s0, ref double s1, ref double s2, ref double s3)
    {
        s0 += alpha * (x - s0);
        s1 += alpha * (s0 - s1);
        s2 += alpha * (s1 - s2);
        s3 += alpha * (s2 - s3);
        return s3;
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
