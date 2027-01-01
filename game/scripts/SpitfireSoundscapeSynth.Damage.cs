using System;

namespace IronSkies.Game;

internal sealed partial class SpitfireSoundscapeSynth
{
    public const int MaxImpactVoices = 12;
    private static readonly double ImpactDcBlockAlpha = 1.0 / (1.0 + Math.Tau * 24.0 * InvRate);

    private struct ImpactVoice
    {
        public bool Active;
        public SpitfireAudioMath.DamageImpactKind Kind;
        public int DelaySamples;
        public int SamplesLeft;
        public int AgeSamples;
        public double PanL, PanR, Strength;

        // Low-frequency damped structural/concussive body (low-Q, <= 2 cycles — zero bell ringing!)
        public double BodyPhase, BodyEndStep, BodySpanStep, BodyPitchEnv, BodyPitchDecay;
        public double BodyEnv, BodyDecay, BodyDrive;

        // Friedlander shockwave overpressure (cannon shell hit / explosion blast / fuel ullage)
        public double ShockGain, ShockRiseSec, ShockPosSec, ShockDecayExp;
        public double ShockHpPrevX, ShockHpPrevY;

        // Primary 2-pole broadband tear / puncture / spray / crunch layer
        public double NoiseEnv, NoiseDecay, NoiseAttackSec;
        public double NoiseLpAlpha, NoiseHpAlpha;
        public double NoiseLp1, NoiseLp2, NoiseHp;

        // Secondary low-end rumble / cabin boom / debris rattle layer
        public double SubEnv, SubDecay, SubLpAlpha, SubLp1, SubLp2;
        public double GranularRate, GranularPhase, GranularHold, GranularDepth;
        public int MicroBurstInterval, MicroBurstCount;

        public uint Rng;
    }

    private readonly ImpactVoice[] _impacts = new ImpactVoice[MaxImpactVoices];
    private int _impactCursor;

    /// <summary>
    /// Backward-compatible airframe hit trigger forwarding to a dry physical
    /// <see cref="SpitfireAudioMath.DamageImpactKind.HeavyBulletHit"/> (retires the legacy bell "ding").
    /// </summary>
    public void TriggerAirframeHit(double bodyY, double strength = 1.0) =>
        TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.HeavyBulletHit, bodyY, strength);

    /// <summary>
    /// Triggers one physically typed damage impact voice at lateral body offset <paramref name="bodyY"/>
    /// with zero heap allocations and zero comical bell ringing (Spec 0187).
    /// </summary>
    public void TriggerDamageImpact(
        SpitfireAudioMath.DamageImpactKind kind,
        double bodyY,
        double strength = 1.0)
    {
        uint seed = NextUInt(ref _rng);
        double clampedStrength = Math.Clamp(double.IsFinite(strength) ? strength : 1.0, 0.25, 1.5);
        double basePan = Math.Clamp(double.IsFinite(bodyY) ? bodyY / 2.2 : 0.0, -0.85, 0.85);
        bool fabricWood = _profile.AirframeMaterial == SpitfireAudioMath.AirframeMaterialKind.FabricWood;

        if (kind == SpitfireAudioMath.DamageImpactKind.FlakShrapnel)
        {
            int count = clampedStrength >= 1.1 ? 4 : (clampedStrength >= 0.7 ? 3 : 2);
            for (int k = 0; k < count; k++)
            {
                uint s = NextUInt(ref _rng);
                double r1 = (s & 0xFF) / 255.0;
                double r2 = ((s >> 8) & 0xFF) / 255.0;
                double pan = Math.Clamp(basePan + (r1 - 0.5) * 0.65, -0.90, 0.90);
                double delay = k == 0 ? 0.0 : (0.007 + k * 0.014 + r2 * 0.010);
                SpawnSingleImpactVoice(kind, pan, clampedStrength * (0.72 + 0.28 * r1), delay, fabricWood, s);
            }
            _recoilRattleEnv = Math.Min(1.0, _recoilRattleEnv + 0.42 * clampedStrength);
            return;
        }

        if (kind == SpitfireAudioMath.DamageImpactKind.AmmoCookOffPop)
        {
            int pops = clampedStrength >= 0.95 ? 3 : 2;
            for (int k = 0; k < pops; k++)
            {
                uint s = NextUInt(ref _rng);
                double r1 = (s & 0xFF) / 255.0;
                double pan = Math.Clamp(basePan + (r1 - 0.5) * 0.40, -0.85, 0.85);
                double delay = k * (0.032 + r1 * 0.034);
                SpawnSingleImpactVoice(kind, pan, clampedStrength * (0.75 + 0.25 * r1), delay, fabricWood, s);
            }
            _recoilRattleEnv = Math.Min(1.0, _recoilRattleEnv + 0.35 * clampedStrength);
            return;
        }

        SpawnSingleImpactVoice(kind, basePan, clampedStrength, delaySec: 0.0, fabricWood, seed);

        double rattleAdd = kind switch
        {
            SpitfireAudioMath.DamageImpactKind.ExplosionBlast => 0.95,
            SpitfireAudioMath.DamageImpactKind.CannonShellHit => 0.85,
            SpitfireAudioMath.DamageImpactKind.GroundCrunch => 0.80,
            SpitfireAudioMath.DamageImpactKind.FuelUllageBlast => 0.75,
            SpitfireAudioMath.DamageImpactKind.WaterSmash => 0.65,
            SpitfireAudioMath.DamageImpactKind.HeavyBulletHit => 0.40,
            _ => 0.22,
        };
        _recoilRattleEnv = Math.Min(1.0, _recoilRattleEnv + rattleAdd * clampedStrength);
    }

    private void SpawnSingleImpactVoice(
        SpitfireAudioMath.DamageImpactKind kind,
        double pan,
        double strength,
        double delaySec,
        bool fabricWood,
        uint seed)
    {
        ref ImpactVoice v = ref _impacts[_impactCursor];
        _impactCursor = (_impactCursor + 1) % MaxImpactVoices;
        var stereo = SpitfireAudioMath.ConstantPowerPan(pan);
        double spread = 0.92 + (seed & 0xFF) / 255.0 * 0.16;

        v = default;
        v.Active = true;
        v.Kind = kind;
        v.DelaySamples = Math.Max(0, (int)(delaySec * Rate));
        v.PanL = stereo.Left;
        v.PanR = stereo.Right;
        v.Strength = strength;
        v.Rng = seed | 1u;
        v.GranularHold = 1.0;

        switch (kind)
        {
            case SpitfireAudioMath.DamageImpactKind.LightBulletHit:
            {
                // Ultra-brief dry skin puncture & damped slap (ZERO bell ring!).
                double dur = fabricWood ? 0.055 : 0.048;
                v.SamplesLeft = (int)(dur * Rate);
                double bodyHi = (fabricWood ? 185.0 : 235.0) * spread;
                double bodyLo = (fabricWood ? 95.0 : 115.0) * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.006);
                v.BodyEnv = fabricWood ? 0.30 : 0.38;
                v.BodyDecay = Math.Exp(-InvRate / (fabricWood ? 0.0085 : 0.0070));
                v.BodyDrive = 1.65;

                v.NoiseEnv = fabricWood ? 0.92 : 1.12;
                v.NoiseDecay = Math.Exp(-InvRate / (fabricWood ? 0.0090 : 0.0062));
                v.NoiseAttackSec = 0.00025;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha((fabricWood ? 1500.0 : 2450.0) * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha((fabricWood ? 300.0 : 420.0) * spread);

                v.SubEnv = 0.30;
                v.SubDecay = Math.Exp(-InvRate / 0.011);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(240.0);
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.HeavyBulletHit:
            {
                // Meaty .50 cal / 13 mm structural punch & aluminum rip with secondary exit tear.
                v.SamplesLeft = (int)(0.098 * Rate);
                double bodyHi = (fabricWood ? 145.0 : 172.0) * spread;
                double bodyLo = (fabricWood ? 64.0 : 72.0) * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.010);
                v.BodyEnv = 0.56;
                v.BodyDecay = Math.Exp(-InvRate / 0.017);
                v.BodyDrive = 1.95;

                v.NoiseEnv = 1.10;
                v.NoiseDecay = Math.Exp(-InvRate / 0.0125);
                v.NoiseAttackSec = 0.0003;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha((fabricWood ? 1350.0 : 1950.0) * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(260.0 * spread);

                v.SubEnv = 0.46;
                v.SubDecay = Math.Exp(-InvRate / 0.024);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(220.0);
                v.MicroBurstInterval = (int)((0.009 + ((seed >> 12) & 0x1F) / 31.0 * 0.007) * Rate);
                v.MicroBurstCount = 1;
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.CannonShellHit:
            {
                // Violent 20-37 mm HE/AP shell strike: micro-Friedlander blast + hollow slam + jagged aluminum tear.
                v.SamplesLeft = (int)(0.290 * Rate);
                v.ShockGain = 0.62;
                v.ShockRiseSec = 0.00045;
                v.ShockPosSec = 0.0060;
                v.ShockDecayExp = 2.0;

                double bodyHi = 118.0 * spread;
                double bodyLo = 38.0 * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.018);
                v.BodyEnv = 0.72;
                v.BodyDecay = Math.Exp(-InvRate / 0.056);
                v.BodyDrive = 2.2;

                v.NoiseEnv = 1.05;
                v.NoiseDecay = Math.Exp(-InvRate / 0.040);
                v.NoiseAttackSec = 0.0004;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha(1680.0 * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(190.0 * spread);

                v.SubEnv = 0.85;
                v.SubDecay = Math.Exp(-InvRate / 0.088);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(190.0);
                v.GranularRate = 68.0 * spread;
                v.GranularDepth = 0.35;
                v.MicroBurstInterval = (int)(0.018 * Rate);
                v.MicroBurstCount = 3;
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.ExplosionBlast:
            {
                // Deep concussive hollow monocoque fuselage WHUMP-THUD (ZERO high bell!).
                v.SamplesLeft = (int)(0.460 * Rate);
                v.ShockGain = 0.82;
                v.ShockRiseSec = 0.0014;
                v.ShockPosSec = 0.0145;
                v.ShockDecayExp = 1.75;

                double bodyHi = 78.0 * spread;
                double bodyLo = 29.0 * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.032);
                v.BodyEnv = 0.78;
                v.BodyDecay = Math.Exp(-InvRate / 0.115);
                v.BodyDrive = 2.0;

                // Dark interior airframe shudder (strictly < 550 Hz).
                v.NoiseEnv = 0.78;
                v.NoiseDecay = Math.Exp(-InvRate / 0.130);
                v.NoiseAttackSec = 0.004;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha(520.0 * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(115.0 * spread);

                v.SubEnv = 1.15;
                v.SubDecay = Math.Exp(-InvRate / 0.175);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(155.0);
                v.GranularRate = 32.0 * spread;
                v.GranularDepth = 0.38;
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.FlakShrapnel:
            {
                // Dry gravelly flak shard tearing through aluminum skin (ZERO chimes!).
                v.SamplesLeft = (int)(0.052 * Rate);
                double bodyHi = (fabricWood ? 155.0 : 190.0) * spread;
                double bodyLo = (fabricWood ? 80.0 : 94.0) * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.006);
                v.BodyEnv = 0.42;
                v.BodyDecay = Math.Exp(-InvRate / 0.0085);
                v.BodyDrive = 1.8;

                v.NoiseEnv = 1.12;
                v.NoiseDecay = Math.Exp(-InvRate / 0.0068);
                v.NoiseAttackSec = 0.00025;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha((fabricWood ? 1350.0 : 2100.0) * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(340.0 * spread);

                v.SubEnv = 0.28;
                v.SubDecay = Math.Exp(-InvRate / 0.013);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(220.0);
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.GroundCrunch:
            {
                // Heavy low-end slam + prolonged ragged granular aluminum buckling/grinding.
                v.SamplesLeft = (int)(0.420 * Rate);
                v.ShockGain = 0.32;
                v.ShockRiseSec = 0.0012;
                v.ShockPosSec = 0.0095;
                v.ShockDecayExp = 2.0;

                double bodyHi = 96.0 * spread;
                double bodyLo = 36.0 * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.024);
                v.BodyEnv = 0.84;
                v.BodyDecay = Math.Exp(-InvRate / 0.062);
                v.BodyDrive = 2.15;

                v.NoiseEnv = 1.02;
                v.NoiseDecay = Math.Exp(-InvRate / 0.165);
                v.NoiseAttackSec = 0.0015;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha(1380.0 * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(170.0 * spread);

                v.SubEnv = 1.35;
                v.SubDecay = Math.Exp(-InvRate / 0.095);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(185.0);
                v.GranularRate = 54.0 * spread;
                v.GranularDepth = 0.68;
                v.MicroBurstInterval = (int)(0.042 * Rate);
                v.MicroBurstCount = 4;
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.WaterSmash:
            {
                // Blunt hydrodynamic belly slap + dense pressurized foaming splash/wash.
                v.SamplesLeft = (int)(0.430 * Rate);
                v.ShockGain = 0.42;
                v.ShockRiseSec = 0.0022;
                v.ShockPosSec = 0.014;
                v.ShockDecayExp = 1.8;

                double bodyHi = 115.0 * spread;
                double bodyLo = 44.0 * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.028);
                v.BodyEnv = 0.64;
                v.BodyDecay = Math.Exp(-InvRate / 0.062);
                v.BodyDrive = 1.75;

                // Rushing pressurized spray with smooth swell.
                v.NoiseEnv = 0.92;
                v.NoiseDecay = Math.Exp(-InvRate / 0.165);
                v.NoiseAttackSec = 0.016;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha(1950.0 * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(360.0 * spread);

                v.SubEnv = 0.95;
                v.SubDecay = Math.Exp(-InvRate / 0.110);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(250.0);
                v.GranularRate = 18.0 * spread;
                v.GranularDepth = 0.25;
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.FuelUllageBlast:
            {
                // Muffled ominous interior WHOOMP + dark expanding fuel fireball rush.
                v.SamplesLeft = (int)(0.440 * Rate);
                v.ShockGain = 0.72;
                v.ShockRiseSec = 0.0085;
                v.ShockPosSec = 0.022;
                v.ShockDecayExp = 1.5;

                double bodyHi = 68.0 * spread;
                double bodyLo = 27.0 * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.042);
                v.BodyEnv = 0.76;
                v.BodyDecay = Math.Exp(-InvRate / 0.115);
                v.BodyDrive = 1.9;

                v.NoiseEnv = 0.84;
                v.NoiseDecay = Math.Exp(-InvRate / 0.145);
                v.NoiseAttackSec = 0.014;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha(620.0 * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(110.0 * spread);

                v.SubEnv = 1.08;
                v.SubDecay = Math.Exp(-InvRate / 0.165);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(180.0);
                v.GranularRate = 24.0 * spread;
                v.GranularDepth = 0.22;
                break;
            }

            case SpitfireAudioMath.DamageImpactKind.AmmoCookOffPop:
            default:
            {
                // Muffled interior brass-case cartridge POP-CRACK inside wing/fuselage ammo bay.
                v.SamplesLeft = (int)(0.072 * Rate);
                v.ShockGain = 0.24;
                v.ShockRiseSec = 0.0003;
                v.ShockPosSec = 0.0028;
                v.ShockDecayExp = 2.2;

                double bodyHi = 215.0 * spread;
                double bodyLo = 102.0 * spread;
                v.BodyEndStep = bodyLo * InvRate;
                v.BodySpanStep = (bodyHi - bodyLo) * InvRate;
                v.BodyPitchEnv = 1.0;
                v.BodyPitchDecay = Math.Exp(-InvRate / 0.007);
                v.BodyEnv = 0.42;
                v.BodyDecay = Math.Exp(-InvRate / 0.011);
                v.BodyDrive = 1.9;

                v.NoiseEnv = 0.94;
                v.NoiseDecay = Math.Exp(-InvRate / 0.0105);
                v.NoiseAttackSec = 0.00025;
                v.NoiseLpAlpha = SpitfireAudioMath.OnePoleAlpha(2150.0 * spread);
                v.NoiseHpAlpha = SpitfireAudioMath.OnePoleAlpha(310.0 * spread);

                v.SubEnv = 0.34;
                v.SubDecay = Math.Exp(-InvRate / 0.016);
                v.SubLpAlpha = SpitfireAudioMath.OnePoleAlpha(260.0);
                break;
            }
        }
    }

    private void RenderDamageImpacts(ref double airL, ref double airR)
    {
        double dcAlpha = ImpactDcBlockAlpha;

        for (int i = 0; i < MaxImpactVoices; i++)
        {
            ref ImpactVoice v = ref _impacts[i];
            if (!v.Active) continue;
            if (v.DelaySamples > 0)
            {
                v.DelaySamples--;
                continue;
            }
            if (--v.SamplesLeft <= 0)
            {
                v.Active = false;
                continue;
            }

            int age = v.AgeSamples++;
            double t = age * InvRate;
            double iNoise = NextNoise(ref v.Rng);

            // 1. Optional Friedlander blast overpressure pulse (DC-blocked so no bass thump DC offset).
            double shock = 0.0;
            if (v.ShockGain > 0.0 && t < v.ShockPosSec * 5.0)
            {
                double rise = t < v.ShockRiseSec ? (t / Math.Max(1e-5, v.ShockRiseSec)) : 1.0;
                double tau = t / Math.Max(1e-4, v.ShockPosSec);
                double pRaw = rise * (1.0 - tau) * Math.Exp(-v.ShockDecayExp * tau);
                double pHpf = dcAlpha * (v.ShockHpPrevY + pRaw - v.ShockHpPrevX);
                v.ShockHpPrevX = pRaw;
                v.ShockHpPrevY = pHpf;
                shock = FastTanh((pHpf + 0.25 * pHpf * pHpf) * 1.9) * v.ShockGain;
            }

            // 2. Heavily damped low-Q structural body thud (saturates into punch, never rings like a bell).
            v.BodyPhase = Wrap(v.BodyPhase + v.BodyEndStep + v.BodySpanStep * v.BodyPitchEnv);
            double bodyRaw = (Sin(v.BodyPhase) + 0.28 * Sin(2.0 * v.BodyPhase)) * v.BodyEnv;
            double body = FastTanh(bodyRaw * v.BodyDrive) * (1.0 / v.BodyDrive);
            v.BodyPitchEnv *= v.BodyPitchDecay;
            v.BodyEnv *= v.BodyDecay;

            // 3. 2-pole broadband tear / puncture / crunch / spray layer with optional granular modulation
            //    and staggered debris micro-transients.
            v.NoiseLp1 += v.NoiseLpAlpha * (iNoise - v.NoiseLp1);
            v.NoiseLp2 += v.NoiseLpAlpha * (v.NoiseLp1 - v.NoiseLp2);
            v.NoiseHp += v.NoiseHpAlpha * (v.NoiseLp2 - v.NoiseHp);
            double bandNoise = (v.NoiseLp2 - v.NoiseHp) * 2.15;

            if (v.MicroBurstCount > 0 && v.MicroBurstInterval > 0 && age > 0 && (age % v.MicroBurstInterval) == 0)
            {
                v.MicroBurstCount--;
                v.NoiseEnv = Math.Min(1.15, v.NoiseEnv + 0.42);
            }

            double granMod = 1.0;
            if (v.GranularDepth > 0.0 && v.GranularRate > 0.0)
            {
                v.GranularPhase += v.GranularRate * InvRate;
                if (v.GranularPhase >= 1.0)
                {
                    v.GranularPhase -= 1.0;
                    double r = 0.5 * (NextNoise(ref v.Rng) + 1.0);
                    v.GranularHold = (1.0 - v.GranularDepth) + v.GranularDepth * (r * r * 1.65);
                }
                granMod = v.GranularHold;
            }

            double attack = t < v.NoiseAttackSec ? (t / Math.Max(1e-5, v.NoiseAttackSec)) : 1.0;
            double tear = bandNoise * v.NoiseEnv * attack * granMod;
            v.NoiseEnv *= v.NoiseDecay;

            // 4. Low-end 2-pole sub/cabin rumble layer.
            v.SubLp1 += v.SubLpAlpha * (iNoise - v.SubLp1);
            v.SubLp2 += v.SubLpAlpha * (v.SubLp1 - v.SubLp2);
            double sub = v.SubLp2 * 3.1 * v.SubEnv;
            v.SubEnv *= v.SubDecay;

            double sig = FastTanh((shock + body + tear + sub) * 0.96) * 0.78 * v.Strength;
            airL += sig * v.PanL;
            airR += sig * v.PanR;
        }
    }

    private static double FastTanh(double x)
    {
        if (x > 2.6) return 0.989;
        if (x < -2.6) return -0.989;
        double x2 = x * x;
        return x * (27.0 + x2) / (27.0 + 9.0 * x2);
    }
}
