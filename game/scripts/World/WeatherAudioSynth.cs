using System;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free, deterministic 44.1 kHz stereo weather ambience synthesiser
/// (rain patter inside/outside cockpit, muffled winter snowstorm wind, and distant
/// rolling thunder from the distance of its flash). Allocation-free in
/// <see cref="SetState"/> and <see cref="Next"/>.
/// </summary>
public sealed class WeatherAudioSynth
{
    public const int Rate = 44_100;
    private const double InvRate = 1.0 / Rate;

    private uint _rngL = 0x7A319D53u;
    private uint _rngR = 0xC49E2B17u;

    // Smoothed target levels.
    private double _rainLevel;
    private double _snowLevel;
    private double _windNorm;
    private double _cockpitMix;

    // Rain DSP filters & droplet impulses.
    private double _rainLpL, _rainLpR;
    private double _rainHpL, _rainHpR;
    private double _dropEnvL, _dropEnvR;
    private double _dropLpL, _dropLpR;
    private double _dropRatePerSample;
    private double _hits = 1.0;
    private double _wet = 1.0; // 1 rain, less for sleet, which falls softer

    // Hailstones: short knocks that let the skin of the aircraft ring.
    private double _hailLevel;
    private double _hailRatePerSample;
    private double _hailPosL, _hailVelL, _hailPosR, _hailVelR;
    private double _hailTone = 0.2;

    // Snowstorm muffled wind DSP filters.
    private double _snowLpL, _snowLpR;
    private double _snowGustPhase;

    // Distant thunder rumble state.
    private double _thunderTarget;
    private double _thunderAttack;
    private double _thunderTone = 0.016;
    private double _thunderCrack;
    private double _thunderEnv;
    private double _thunderRoll = 1.0;
    private double _thunderLpL, _thunderLpR;
    private double _thunderSubPhase;

    public bool IsActive =>
        _rainLevel > 1e-4
        || _snowLevel > 1e-4
        || _hailLevel > 1e-4
        || _thunderEnv > 1e-4
        || _thunderTarget > 1e-4;

    public void SetState(
        in WeatherVisualParams visual,
        bool cockpitView,
        double canopyOpenFraction,
        double deltaSeconds,
        double airspeedMs = 0.0)
    {
        double dt = Math.Clamp(deltaSeconds, 0.0, 0.25);
        double smooth = 1.0 - Math.Exp(-6.0 * dt);

        double targetRain = Math.Clamp(visual.RainIntensity, 0.0, 1.0);
        double targetSnow = Math.Clamp(visual.SnowIntensity, 0.0, 1.0);
        double targetHail = Math.Clamp(visual.HailIntensity, 0.0, 1.0);
        double targetWet = targetRain > 1e-3 ? targetRain / (targetRain + targetSnow) : 1.0;
        double targetWind = Math.Clamp(visual.WindSpeedMs / 25.0, 0.0, 1.0);
        double open = Math.Clamp(canopyOpenFraction, 0.0, 1.0);
        double targetCockpit = cockpitView ? (1.0 - 0.72 * open) : 0.0;

        _rainLevel += (targetRain - _rainLevel) * smooth;
        _snowLevel += (targetSnow - _snowLevel) * smooth;
        _hailLevel += (targetHail - _hailLevel) * smooth;
        _wet += (targetWet - _wet) * smooth;
        _windNorm += (targetWind - _windNorm) * smooth;
        _cockpitMix += (targetCockpit - _cockpitMix) * smooth;

        // A moving aircraft runs into more drops, and they hit harder. Drops fall at about 7 m/s; the ear
        // hears far less than the 20 times more water at 140 m/s, so this share is an estimate.
        double targetHits = 1.0 + 1.5 * Math.Clamp(airspeedMs / 140.0, 0.0, 1.0);
        _hits += (targetHits - _hits) * smooth;
        _dropRatePerSample = _rainLevel * 0.0045 * _hits;
        _hailRatePerSample = _hailLevel * 0.0012 * _hits; // about 50 to 130 stones per second
    }

    /// <summary>
    /// Thunder that arrives now from a flash at a distance. Near thunder starts with a crack; the air takes
    /// the high notes out of distant thunder, and echoes make it longer and softer at the start.
    /// </summary>
    public void Thunder(double distanceM)
    {
        double loud = 1.0 / (1.0 + Math.Max(distanceM, 0.0) / 2_500.0);
        if (loud < 0.5 * _thunderEnv)
        {
            return; // drowned by a nearer one
        }

        _thunderTarget = loud;
        _thunderAttack = 1.0 / (Rate * (0.004 + distanceM / 12_000.0));
        _thunderTone = 0.010 + 0.10 * Math.Exp(-distanceM / 1_800.0);
        _thunderCrack = distanceM < 3_000.0 ? 1.0 - distanceM / 3_000.0 : 0.0;
    }

    public void Next(out float left, out float right)
    {
        if (!IsActive)
        {
            left = 0.0f;
            right = 0.0f;
            return;
        }

        double nL = NextNoise(ref _rngL);
        double nR = NextNoise(ref _rngR);

        double outL = 0.0;
        double outR = 0.0;

        // 1. Rain wash + cockpit/exterior patter
        if (_rainLevel > 1e-4)
        {
            // Exterior rain: bright 3.5 kHz wash; closed cockpit: muffled 750 Hz roof patter.
            double lpAlpha = 0.34 - 0.24 * _cockpitMix;
            _rainLpL += lpAlpha * (nL - _rainLpL);
            _rainLpR += lpAlpha * (nR - _rainLpR);
            _rainHpL += 0.025 * (_rainLpL - _rainHpL);
            _rainHpR += 0.025 * (_rainLpR - _rainHpR);
            double washL = _rainLpL - _rainHpL;
            double washR = _rainLpR - _rainHpR;

            if (NextUnit(ref _rngL) < _dropRatePerSample)
            {
                _dropEnvL = Math.Min(1.0, _dropEnvL + 0.45 + 0.45 * NextUnit(ref _rngL));
            }
            if (NextUnit(ref _rngR) < _dropRatePerSample)
            {
                _dropEnvR = Math.Min(1.0, _dropEnvR + 0.45 + 0.45 * NextUnit(ref _rngR));
            }
            _dropEnvL *= 0.988;
            _dropEnvR *= 0.988;

            double dropFilter = (0.22 - 0.12 * _cockpitMix) * (0.4 + 0.6 * _wet);
            _dropLpL += dropFilter * (nL * _dropEnvL - _dropLpL);
            _dropLpR += dropFilter * (nR * _dropEnvR - _dropLpR);

            double rainGain = (0.11 - 0.035 * _cockpitMix) * _rainLevel * _hits;
            double patterGain = (0.14 + 0.06 * _cockpitMix) * _rainLevel * _hits;
            outL += washL * rainGain + _dropLpL * patterGain;
            outR += washR * rainGain + _dropLpR * patterGain;
        }

        // 2. Muffled winter snowstorm wind ambience
        if (_snowLevel > 1e-4)
        {
            _snowGustPhase += 0.32 * InvRate;
            if (_snowGustPhase >= 1.0) _snowGustPhase -= 1.0;
            double gust = 0.72 + 0.28 * Math.Sin(Math.Tau * _snowGustPhase);

            // Soft low-pass wind (much darker/quieter than rain).
            double snowAlpha = 0.028 + 0.022 * _windNorm - 0.015 * _cockpitMix;
            _snowLpL += snowAlpha * (nL - _snowLpL);
            _snowLpR += snowAlpha * (nR - _snowLpR);

            double snowGain = (0.075 + 0.065 * _windNorm) * (1.0 - 0.35 * _cockpitMix) * _snowLevel * gust;
            outL += _snowLpL * snowGain;
            outR += _snowLpR * snowGain;
        }

        // 3. Hail on metal and glass
        if (_hailLevel > 1e-4)
        {
            Knock(ref _rngL, ref _hailPosL, ref _hailVelL);
            Knock(ref _rngR, ref _hailPosR, ref _hailVelR);
            double hailGain = 0.34 - 0.10 * _cockpitMix;
            outL += _hailPosL * hailGain;
            outR += _hailPosR * hailGain;
        }

        // 4. Distant thunder rumble
        if (_thunderEnv > 1e-4 || _thunderTarget > 1e-4)
        {
            if (_thunderTarget > _thunderEnv)
            {
                _thunderEnv = Math.Min(_thunderTarget, _thunderEnv + _thunderTarget * _thunderAttack);
            }
            else
            {
                _thunderTarget = 0.0;
                _thunderEnv *= 0.999991; // 2.5 s to a third
            }

            // Sound from different parts of the channel arrives one after the other: it rolls.
            _thunderRoll += 0.00006 * ((nL > 0.0 ? 1.45 : 0.35) - _thunderRoll) * 4.0;
            _thunderCrack *= 0.99985;
            _thunderSubPhase += 52.0 * InvRate;
            if (_thunderSubPhase >= 1.0) _thunderSubPhase -= 1.0;
            double sub = Math.Sin(Math.Tau * _thunderSubPhase);

            _thunderLpL += _thunderTone * (nL - _thunderLpL);
            _thunderLpR += _thunderTone * (nR - _thunderLpR);
            // A narrower filter passes less sound; that is made up for.
            double even = Math.Sqrt(0.016 / _thunderTone) * _thunderRoll;
            double rumble = ((0.82 * _thunderLpL * even + 0.18 * sub * 0.35) + 0.5 * _thunderCrack * nL) * _thunderEnv;
            double rumbleR = ((0.82 * _thunderLpR * even + 0.18 * sub * 0.35) + 0.5 * _thunderCrack * nR) * _thunderEnv;
            double thunderGain = 0.32 * (1.0 - 0.35 * _cockpitMix);
            outL += rumble * thunderGain;
            outR += rumbleR * thunderGain;
        }

        left = (float)Math.Clamp(outL, -0.85, 0.85);
        right = (float)Math.Clamp(outR, -0.85, 0.85);
    }

    // A stone strikes a damped spring of 700 to 2,200 Hz.
    private void Knock(ref uint seed, ref double position, ref double velocity)
    {
        if (NextUnit(ref seed) < _hailRatePerSample)
        {
            double size = NextUnit(ref seed);
            velocity += (0.15 + 0.85 * size * size) * (NextUnit(ref seed) < 0.5 ? -1.0 : 1.0) * _hailTone;
            _hailTone = 0.10 + 0.21 * NextUnit(ref seed);
        }

        velocity = (velocity - _hailTone * _hailTone * position) * 0.991;
        position += velocity;
    }

    private static uint NextUInt(ref uint seed)
    {
        seed ^= seed << 13;
        seed ^= seed >> 17;
        seed ^= seed << 5;
        return seed;
    }

    private static double NextUnit(ref uint seed) => NextUInt(ref seed) * (1.0 / uint.MaxValue);

    private static double NextNoise(ref uint seed) => NextUInt(ref seed) * (2.0 / uint.MaxValue) - 1.0;
}
