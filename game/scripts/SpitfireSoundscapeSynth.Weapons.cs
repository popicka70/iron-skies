using System;

namespace IronSkies.Game;

internal sealed partial class SpitfireSoundscapeSynth
{
    public const int MaxGunVoices = 16;
    private static readonly double GunDcBlockAlpha = 1.0 / (1.0 + Math.Tau * 24.0 * InvRate);

    private struct GunVoice
    {
        public bool Active;
        public int SamplesLeft, AgeSamples, CaseDelaySamples, BreechDelaySamples;
        public double PanL, PanR, GainScale;

        // 1. Asymmetric Friedlander propellant muzzle-blast shockwave (dominant on cannons >= 15 mm)
        public double ShockGain, ShockRiseSec, ShockPosSec, ShockDecayExp, ShockDrive;
        public double ShockHpPrevX, ShockHpPrevY;

        // 2. Saturated multi-harmonic gun-bay / recoil concussion body (never a bare sine)
        public double BodyPhase, EndStep, PitchSpanStep, PitchEnv, PitchDecay;
        public double BodyEnv, BodyDecay, BodyDrive;

        // 3a. Midband muzzle crack / bark (2-pole BP fills 250-2500 Hz authentically)
        public double BarkEnv, BarkDecay, BarkLpAlpha, BarkHpAlpha;
        public double BarkLp1, BarkLp2, BarkHp;

        // 3b. Rolling low-frequency blast boom tail (grows strongly from 15 mm -> 37 mm)
        public double BoomEnv, BoomDecay, BoomLpAlpha;
        public double BoomLp1, BoomLp2;

        // 4. Mechanical bolt clatter (MGs) vs heavy steel breech slam (cannons) + subtle MG brass clink
        public double BoltGain, BoltDecay, BoltEnv;
        public double BreechEnv, BreechDecay, BreechLpAlpha, BreechLp;
        public double CaseEnv, CaseDecay, CaseStep1, CaseStep2, CasePhase1, CasePhase2;

        public uint Rng;
    }

    private readonly GunVoice[] _guns = new GunVoice[MaxGunVoices];
    private int _gunCursor;

    /// <summary>Triggers one fixed wing/nose-gun shot synced to <c>WeaponSystem.SlotFiredCount</c>.</summary>
    public void TriggerGunShot(SpitfireAudioMath.GunCalibre calibre, double pan, double strength = 1.0) =>
        TriggerGunShot(calibre, pan, strength, SpitfireAudioMath.DefaultCaliberMm(calibre));

    /// <summary>
    /// Triggers one fixed gun shot continuously scaled by physical bore diameter
    /// (<c>7.7 .. 37.0 mm</c>) so machine guns stay crisp and snappy while autocannons and heavy
    /// cannons hit progressively lower, louder, and more explosive (Spec 0187, 0 B alloc).
    /// </summary>
    public void TriggerGunShot(
        SpitfireAudioMath.GunCalibre calibre,
        double pan,
        double strength,
        double caliberMm)
    {
        if (!_profile.HasForwardGuns)
        {
            return;
        }

        double calMm = double.IsFinite(caliberMm) && caliberMm > 1.0
            ? Math.Clamp(caliberMm, 6.5, 45.0)
            : SpitfireAudioMath.DefaultCaliberMm(calibre);

        ref GunVoice v = ref _guns[_gunCursor];
        _gunCursor = (_gunCursor + 1) % MaxGunVoices;
        uint seed = NextUInt(ref _rng);
        double jitter = 0.965 + (seed & 0xFF) / 255.0 * 0.07; // ±3.5% organic shot-to-shot variation
        var stereo = SpitfireAudioMath.ConstantPowerPan(pan);
        double gainScale = Math.Clamp(double.IsFinite(strength) ? strength : 1.0, 0.2, 1.5);

        // Smooth logarithmic bore scale u in [0 (7.7 mm) .. 1 (37 mm)] + cannon crossover.
        double u = Math.Clamp(Math.Log(calMm / 7.7) / Math.Log(37.0 / 7.7), 0.0, 1.0);
        double cannonMix = SmoothStep(calMm, 13.5, 20.0);     // 0 on 7.7-13 mm MGs, 0.35 on 15 mm, 1 on >=20 mm
        double heavyCannon = SmoothStep(calMm, 21.0, 35.0);   // 0 on <=21 mm, 0.69 on 30 mm, 1 on 37 mm

        double durSec = 0.056 + 0.145 * u * u + 0.155 * heavyCannon; // ~56 ms (7.7) .. 145 ms (20) .. 255 ms (30) .. 355 ms (37)
        double startHz = (335.0 * Math.Pow(7.7 / calMm, 0.88)) * jitter;
        double endHz = (158.0 * Math.Pow(7.7 / calMm, 1.12)) * jitter;
        double bodyDecaySec = 0.0095 + 0.036 * u * u + 0.038 * heavyCannon;
        double pitchDecaySec = 0.007 + 0.015 * u;

        // Friedlander blast pulse width scales physically with bore diameter (~1.2 ms .. 10.5 ms).
        double shockPosSec = 0.0012 + 0.0044 * u + 0.0052 * u * u;
        double shockGain = 0.15 + 0.28 * u + 0.42 * cannonMix + 0.36 * heavyCannon;

        // Two-band muzzle bark (fills 250-2500 Hz authentically) + rolling low blast boom tail.
        double barkHiHz = Math.Clamp((3350.0 * Math.Pow(7.7 / calMm, 0.84)) * jitter, 760.0, 3800.0);
        double barkLoHz = Math.Clamp((620.0 * Math.Pow(7.7 / calMm, 1.02)) * jitter, 110.0, 720.0);
        double barkDecaySec = 0.010 + 0.038 * u + 0.048 * heavyCannon;

        double boomCutHz = Math.Clamp((420.0 * Math.Pow(7.7 / calMm, 0.72)) * jitter, 130.0, 480.0);
        double boomDecaySec = 0.016 + 0.052 * cannonMix + 0.095 * heavyCannon;
        double boomGain = 0.07 + 0.20 * u + 0.56 * cannonMix + 0.46 * heavyCannon;

        double masterCalGain = (0.54 + 0.38 * u + 0.22 * cannonMix + 0.16 * heavyCannon) * gainScale;

        v = default;
        v.Active = true;
        v.SamplesLeft = (int)(durSec * Rate);
        v.PanL = stereo.Left;
        v.PanR = stereo.Right;
        v.GainScale = masterCalGain;
        v.Rng = seed | 1u;

        v.ShockGain = shockGain;
        v.ShockRiseSec = 0.00018 + 0.00038 * u;
        v.ShockPosSec = shockPosSec;
        v.ShockDecayExp = 2.35 - 0.55 * cannonMix;
        v.ShockDrive = 1.65 + 0.70 * cannonMix;

        v.EndStep = endHz * InvRate;
        v.PitchSpanStep = (startHz - endHz) * InvRate;
        v.PitchEnv = 1.0;
        v.PitchDecay = Math.Exp(-InvRate / pitchDecaySec);
        v.BodyEnv = 0.26 + 0.34 * u + 0.26 * cannonMix + 0.16 * heavyCannon;
        v.BodyDecay = Math.Exp(-InvRate / bodyDecaySec);
        v.BodyDrive = 1.55 + 0.85 * cannonMix;

        v.BarkEnv = 0.68 + 0.34 * u + 0.34 * cannonMix + 0.16 * heavyCannon;
        v.BarkDecay = Math.Exp(-InvRate / barkDecaySec);
        v.BarkLpAlpha = SpitfireAudioMath.OnePoleAlpha(barkHiHz);
        v.BarkHpAlpha = SpitfireAudioMath.OnePoleAlpha(barkLoHz);

        v.BoomEnv = boomGain;
        v.BoomDecay = Math.Exp(-InvRate / boomDecaySec);
        v.BoomLpAlpha = SpitfireAudioMath.OnePoleAlpha(boomCutHz);

        // Machine guns keep snappy mechanical bolt clatter & subtle brass; cannons get heavy steel breech slam (zero dainty bell!).
        v.BoltGain = (0.30 - 0.16 * cannonMix);
        v.BoltEnv = 1.0;
        v.BoltDecay = Math.Exp(-InvRate / (0.0038 + 0.0030 * u));

        if (cannonMix > 0.25)
        {
            v.BreechDelaySamples = (int)((0.016 + 0.012 * heavyCannon) * Rate);
            v.BreechEnv = 0.36 * cannonMix + 0.20 * heavyCannon;
            v.BreechDecay = Math.Exp(-InvRate / (0.014 + 0.010 * heavyCannon));
            v.BreechLpAlpha = SpitfireAudioMath.OnePoleAlpha(520.0 - 160.0 * heavyCannon);
            v.CaseEnv = 0.0; // Never play dainty brass-coin tinkle on autocannons / heavy cannons
        }
        else
        {
            v.CaseDelaySamples = (int)((0.032 + ((seed >> 8) & 0x3F) / 63.0 * 0.024) * Rate);
            v.CaseEnv = 0.022 * (1.0 - cannonMix);
            v.CaseDecay = Math.Exp(-InvRate / 0.011);
            v.CaseStep1 = (5400.0 - 900.0 * u) * jitter * InvRate;
            v.CaseStep2 = (7850.0 - 1300.0 * u) * jitter * InvRate;
        }

        double recoilBoost = 0.12 + 0.18 * u + 0.24 * cannonMix + 0.24 * heavyCannon;
        _recoilRattleEnv = Math.Min(1.0, _recoilRattleEnv + recoilBoost);
    }

    private void RenderWeaponShots(ref double rawWepL, ref double rawWepR, double crackTrans)
    {
        double dcAlpha = GunDcBlockAlpha;
        double cockpitBreechScale = 0.45 + 0.55 * _cockpitMix;

        for (int i = 0; i < MaxGunVoices; i++)
        {
            ref GunVoice v = ref _guns[i];
            if (!v.Active) continue;
            if (--v.SamplesLeft <= 0)
            {
                v.Active = false;
                continue;
            }

            int age = v.AgeSamples++;
            double t = age * InvRate;
            double gWhite = NextNoise(ref v.Rng);

            // 1. Friedlander propellant blast wave (DC-blocked, asymmetrically saturated).
            double shock = 0.0;
            if (t < v.ShockPosSec * 5.0)
            {
                double rise = t < v.ShockRiseSec ? (t / Math.Max(1e-5, v.ShockRiseSec)) : 1.0;
                double tau = t / Math.Max(1e-4, v.ShockPosSec);
                double pRaw = rise * (1.0 - tau) * Math.Exp(-v.ShockDecayExp * tau);
                double pHpf = dcAlpha * (v.ShockHpPrevY + pRaw - v.ShockHpPrevX);
                v.ShockHpPrevX = pRaw;
                v.ShockHpPrevY = pHpf;
                shock = FastTanh((pHpf + 0.30 * pHpf * pHpf) * v.ShockDrive) * v.ShockGain;
            }

            // 2. Saturated multi-harmonic recoil / concussion body.
            v.BodyPhase = Wrap(v.BodyPhase + v.EndStep + v.PitchSpanStep * v.PitchEnv);
            double bodyHarm = (Sin(v.BodyPhase) + 0.38 * Sin(2.0 * v.BodyPhase) + 0.16 * Sin(3.0 * v.BodyPhase)) * v.BodyEnv;
            double body = FastTanh(bodyHarm * v.BodyDrive) * (1.0 / v.BodyDrive);
            v.PitchEnv *= v.PitchDecay;
            v.BodyEnv *= v.BodyDecay;

            // 3a. Two-pole midband muzzle bark / crack (transmitted strongly outside, warm inside).
            v.BarkLp1 += v.BarkLpAlpha * (gWhite - v.BarkLp1);
            v.BarkLp2 += v.BarkLpAlpha * (v.BarkLp1 - v.BarkLp2);
            v.BarkHp += v.BarkHpAlpha * (v.BarkLp2 - v.BarkHp);
            double bark = (v.BarkLp2 - v.BarkHp) * 2.25 * v.BarkEnv * (0.56 + 0.44 * crackTrans);
            v.BarkEnv *= v.BarkDecay;

            // 3b. Rolling low-frequency blast boom tail (conducts strongly into cockpit AND outside).
            v.BoomLp1 += v.BoomLpAlpha * (gWhite - v.BoomLp1);
            v.BoomLp2 += v.BoomLpAlpha * (v.BoomLp1 - v.BoomLp2);
            double boom = v.BoomLp2 * 3.15 * v.BoomEnv;
            v.BoomEnv *= v.BoomDecay;

            // 4. Dry bolt clatter (MGs) or delayed heavy steel breech slam (cannons) + subtle MG casing.
            double bolt = (gWhite - v.BarkLp2) * v.BoltEnv * v.BoltGain;
            v.BoltEnv *= v.BoltDecay;

            double breech = 0.0;
            if (v.BreechEnv > 1e-4 && age >= v.BreechDelaySamples)
            {
                v.BreechLp += v.BreechLpAlpha * (gWhite - v.BreechLp);
                breech = v.BreechLp * 2.2 * v.BreechEnv * cockpitBreechScale;
                v.BreechEnv *= v.BreechDecay;
            }

            double tinkle = 0.0;
            if (v.CaseEnv > 1e-4 && age >= v.CaseDelaySamples)
            {
                v.CasePhase1 = Wrap(v.CasePhase1 + v.CaseStep1);
                v.CasePhase2 = Wrap(v.CasePhase2 + v.CaseStep2);
                tinkle = v.CaseEnv * (Sin(v.CasePhase1) + 0.65 * Sin(v.CasePhase2)) * _cockpitMix;
                v.CaseEnv *= v.CaseDecay;
            }

            double sample = FastTanh((shock + body + bark + boom + bolt + breech) * 1.05) * v.GainScale + tinkle;
            rawWepL += sample * v.PanL;
            rawWepR += sample * v.PanR;
        }
    }

    private static double SmoothStep(double x, double edge0, double edge1)
    {
        double t = Math.Clamp((x - edge0) / Math.Max(1e-6, edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
