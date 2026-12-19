using System;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Pure C# procedural bomb/rocket/drop-tank detonation audio synthesizer (spec 0057).
/// Schedules up to 32 simultaneous blasts with speed-of-sound (<c>d / 343 m/s</c>) acoustic
/// arrival delay, distance-dependent high-frequency attenuation, yield-scaled N-wave crack
/// and sub-bass pressure thump, medium-keyed tail (water splash/roar, masonry rumble,
/// buried muted thump, fuel whoosh, thermite crackle), stereo pan, and canopy damping.
/// Zero managed allocations per sample or event.
/// </summary>
public sealed class DetonationAudioSynth
{
    public const int Rate = 22050;
    public const int MaxVoices = 32;
    public const double MaxAudibleDistanceM = 12_000.0;
    public const double SpeedOfSoundMs = 343.0;

    private struct Voice
    {
        public bool Active;
        public double DelayRemainingSec;
        public double ElapsedSec;
        public double DurationSec;
        public double Gain;
        public double Pan; // -1 left .. +1 right
        public double CubeRootYield;
        public double DistanceFrac; // 0 close .. 1 far
        public double LpState;
        public double SubPhase;
        public double SubFreqHz;
        public ImpactMediumKind Medium;
        public WarheadClass Warhead;
        public bool IsBuried;
        public bool IsKinetic;
        public bool IsFuel;
        public uint NoiseState;
    }

    private readonly Voice[] _voices = new Voice[MaxVoices];
    private int _cursor;
    private int _activeCount;
    private double _canopyDamp = 1.0;
    private uint _seed = 0x91D0_57B0u;

    public bool IsActive => _activeCount > 0;
    public int ActiveVoiceCount => _activeCount;

    public void SetListenerContext(bool cockpitView, double canopyOpenFraction)
    {
        if (!cockpitView)
        {
            _canopyDamp = 1.0;
            return;
        }
        double open = Math.Clamp(double.IsFinite(canopyOpenFraction) ? canopyOpenFraction : 0.0, 0.0, 1.0);
        _canopyDamp = 0.42 + 0.58 * open;
    }

    public void Clear()
    {
        Array.Clear(_voices);
        _activeCount = 0;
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
        if (isKinetic && dist > 1500.0)
        {
            return -1.0;
        }

        double delaySec = Math.Clamp(dist / SpeedOfSoundMs, 0.0, 30.0);
        double distNorm = Math.Clamp(dist / MaxAudibleDistanceM, 0.0, 1.0);
        double atten = 1.0 / (1.0 + dist / (110.0 + 38.0 * c));
        double baseGain = Math.Clamp((isKinetic ? 0.25 : 0.72) * (0.45 + 0.14 * c) * atten, 0.0, 1.15);
        if (baseGain < 0.008)
        {
            return -1.0;
        }

        double pan = dist > 1e-3
            ? Math.Clamp((relativePosFromListener / dist).Dot(listenerRightUnit), -1.0, 1.0)
            : 0.0;

        int slot = FindSlot();
        ref Voice v = ref _voices[slot];
        bool wasActive = v.Active;
        v = new Voice
        {
            Active = true,
            DelayRemainingSec = delaySec,
            ElapsedSec = 0.0,
            DurationSec = isKinetic
                ? 0.55
                : Math.Clamp((isFuel ? 2.8 : (profile.IsWater ? 3.2 : 1.6)) + 0.42 * c, 1.1, 6.5),
            Gain = baseGain,
            Pan = pan,
            CubeRootYield = c,
            DistanceFrac = distNorm,
            LpState = 0.0,
            SubPhase = 0.0,
            SubFreqHz = Math.Clamp(92.0 / Math.Pow(c, 0.42), 26.0, 88.0),
            Medium = evt.Medium,
            Warhead = evt.Warhead,
            IsBuried = evt.IsBuriedOrInterior,
            IsKinetic = isKinetic,
            IsFuel = isFuel,
            NoiseState = NextSeed(),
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

        const double dt = 1.0 / Rate;
        double sumL = 0.0;
        double sumR = 0.0;
        int active = 0;

        for (int i = 0; i < MaxVoices; i++)
        {
            ref Voice v = ref _voices[i];
            if (!v.Active) continue;

            if (v.DelayRemainingSec > 0.0)
            {
                v.DelayRemainingSec -= dt;
                active++;
                continue;
            }

            double t = v.ElapsedSec;
            if (t >= v.DurationSec)
            {
                v.Active = false;
                continue;
            }
            v.ElapsedSec += dt;
            active++;

            double norm = t / v.DurationSec;
            double white = NextNoise(ref v.NoiseState);

            // Distance & buried/water low-pass coefficient (1 = bright crack, 0.03 = muffled boom).
            double brightness = v.IsBuried ? 0.08 : (v.Medium == ImpactMediumKind.Water ? 0.16 : 0.48);
            brightness *= 1.0 - 0.82 * Math.Sqrt(v.DistanceFrac);
            if (v.IsFuel) brightness *= 0.42;
            v.LpState += brightness * (white - v.LpState);

            double sample = 0.0;
            if (v.IsKinetic)
            {
                double env = Math.Exp(-t * 8.0);
                sample = v.LpState * env * 0.85;
            }
            else if (v.Warhead == WarheadClass.IncendiaryThermite)
            {
                double crackle = Math.Abs(white) > 0.82 ? white * 1.4 : white * 0.25;
                double env = Math.Exp(-norm * 3.0) * Math.Min(1.0, t * 40.0);
                sample = (v.LpState * 0.4 + crackle * 0.6) * env;
            }
            else if (v.IsFuel)
            {
                double env = Math.Min(1.0, t / 0.14) * Math.Exp(-norm * 2.4);
                sample = v.LpState * env * 1.25;
            }
            else
            {
                // Yield-scaled N-wave crack + sub-bass pressure thump + medium-keyed tail.
                double crackEnv = v.IsBuried ? 0.0 : Math.Exp(-t * (16.0 / Math.Pow(v.CubeRootYield, 0.30)));
                double crack = white * crackEnv * (1.0 - v.DistanceFrac * 0.85) * (v.Medium == ImpactMediumKind.Water ? 0.30 : 0.90);

                double instFreq = v.SubFreqHz * (1.0 + 0.65 * Math.Exp(-t * 9.0));
                v.SubPhase += 2.0 * Math.PI * instFreq * dt;
                double subEnv = Math.Min(1.0, t * 110.0) * Math.Exp(-norm * 4.5);
                double sub = Math.Sin(v.SubPhase) * subEnv * (v.IsBuried ? 0.85 : 0.65);

                double tailRate = v.Medium switch
                {
                    ImpactMediumKind.Water => 1.8,
                    ImpactMediumKind.UrbanStructure => 2.1,
                    _ => 3.1,
                };
                double tailEnv = Math.Min(1.0, t * 22.0) * Math.Exp(-norm * tailRate);
                double tail = v.LpState * tailEnv * (v.Medium == ImpactMediumKind.Water ? 1.10 : 0.92);

                sample = crack + sub + tail;
            }

            double outGain = sample * v.Gain * _canopyDamp;
            double ang = (v.Pan + 1.0) * (Math.PI * 0.25);
            sumL += outGain * Math.Cos(ang);
            sumR += outGain * Math.Sin(ang);
        }

        _activeCount = active;
        // Soft tanh limiter prevents digital clipping during 12-bomb heavy sticks.
        left = (float)Math.Tanh(sumL);
        right = (float)Math.Tanh(sumR);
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
