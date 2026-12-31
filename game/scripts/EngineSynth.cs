using System;

namespace IronSkies.Game;

internal readonly record struct EngineSoundInput(
    double Rpm, double Load, double Damage = 0, bool Burning = true,
    bool Feathered = false, double ShiftM = 0, double ManifoldInHg = 0,
    double DopplerRatio = 1.0);

// Presentation only. The offline renderer links this exact source, without Godot or the flight model.
internal sealed class EngineSynth
{
    public const int Rate = 44_100;
    private const int TableSize = 2048;
    private static readonly float[] Sine = BuildSine();
    private static readonly double CockpitFilter = LowPass(680);
    private readonly Voice[] _voices;
    private readonly double _level;
    private readonly bool _limitRoarMix;
    private uint _random = 0x9E3779B9u;
    private double _wind, _windGain, _cabinL, _cabinR, _inside;

    public EngineSynth(EngineSoundData?[] data, double[] diameters, double[] pans, double[] ratedRpms,
        bool roarEnabled = true)
    {
        _voices = new Voice[data.Length];
        _level = 0.64 / Math.Sqrt(data.Length);
        for (int i = 0; i < data.Length; i++)
        {
            _voices[i] = new Voice(data[i], diameters[i], pans[i], ratedRpms[i], i, data.Length, roarEnabled);
            _limitRoarMix |= roarEnabled && data[i] is { IsDirectThrust: false, OutletCount: > 0 };
        }
    }

    public static double FiringHz(double rpm, int cylinders) => rpm * cylinders / 120;
    public static double PropHz(double rpm, double ratio, int blades) => RotorHz(rpm * ratio, blades);
    public static double RotorHz(double rpm, int blades) => rpm * blades / 60;

    public static double OutletVelocity(EngineSoundData data, double rpm, double manifoldInHg, double ambientPa)
    {
        const double gasConstant = 287.05;
        double chargeDensity = manifoldInHg * 3386.389 / (gasConstant * 330);
        double exhaustDensity = ambientPa / (gasConstant * 900);
        double massFlow = data.DisplacementL * 0.001 * rpm / 120 * 0.85 * chargeDensity;
        return massFlow / (exhaustDensity * OutletArea(data));
    }

    public static double ExhaustPeakHz(double velocity, double diameterM) => 0.2 * velocity / diameterM;

    private static double OutletArea(EngineSoundData data) =>
        Math.PI / 4 * data.OutletCount * data.OutletDiameterM * data.OutletDiameterM;

    public static double ExhaustGain(string exhaust, double velocity, double load)
    {
        double u = velocity / 215;
        double u2 = u * u;
        double u4 = u2 * u2;
        double transmission = exhaust switch
        {
            "stubs" => 1, "collector" => 0.62, "dampers" => 0.38, "turbo" => 0.24,
            _ => throw new ArgumentOutOfRangeException(nameof(exhaust), exhaust, "Unknown exhaust kind."),
        };
        // Lighthill U^8 power (U^4 pressure), with a soft ceiling outside the subsonic fit.
        return 0.43 * transmission * (0.36 + 0.64 * load) * u4 / Math.Sqrt(1 + u4 * u4);
    }

    public static double TipMach(double rpm, double ratio, double diameter, double speed, double soundSpeed)
    {
        double tip = Math.PI * diameter * rpm * ratio / 60;
        return Math.Sqrt(tip * tip + speed * speed) / soundSpeed;
    }

    public void SetEnvironment(double speed, bool cockpit, double seconds)
    {
        double mix = 1 - Math.Exp(-14 * seconds);
        _inside += ((cockpit ? 1 : 0) - _inside) * mix;
        _windGain += (0.006 + 0.12 * Math.Clamp(speed / 175, 0, 1) - _windGain) * mix;
    }

    public void SetEngine(int index, EngineSoundInput input, double speed, double altitude, double seconds) =>
        _voices[index].Set(input, speed, altitude, seconds);

    public void Next(out float left, out float right)
    {
        _wind += 0.055 * (Noise(ref _random) - _wind);
        double l = _wind * _windGain;
        double r = l;
        foreach (var voice in _voices)
        {
            double sample = voice.Next(_inside) * _level;
            l += sample * voice.Left;
            r += sample * voice.Right;
        }
        _cabinL += CockpitFilter * (l - _cabinL);
        _cabinR += CockpitFilter * (r - _cabinR);
        l += _inside * (0.7 * _cabinL - 0.87 * l);
        r += _inside * (0.7 * _cabinR - 0.87 * r);
        left = (float)(_limitRoarMix ? LimitPeak(l) : Math.Clamp(l, -1, 1));
        right = (float)(_limitRoarMix ? LimitPeak(r) : Math.Clamp(r, -1, 1));
    }

    // Preserve ordinary levels; soften rare summed blowdown peaks instead of hard-clipping them.
    private static double LimitPeak(double sample)
    {
        const double knee = 0.8;
        double over = Math.Abs(sample) - knee;
        return over <= 0 ? sample : Math.CopySign(knee + (1 - knee) * over / (1 - knee + over), sample);
    }

    private sealed class Voice
    {
        private readonly EngineSoundData? _data;
        private readonly float[]? _soft, _hard;
        private readonly double _diameter, _ratedRpm, _detune, _size, _exhaust, _resonance, _radius2, _feed;
        private readonly bool _exposedTwinRow, _isJet, _isRocket;
        private readonly bool _hasRoar;
        private readonly double _blowdown, _roarAreaScale;
        private uint _random;
        private uint _roarRandom;
        private double _map, _roarB, _roarA1, _roarA2, _roarZ1, _roarZ2, _roarGain;
        private double _roarTail, _roarTailStep;
        private double _cycle, _prop, _rotor, _rotor2, _shaft;
        private double _cycleStep, _propStep, _rotorStep, _rotorStep2, _shaftStep;
        private double _rpm, _load, _burn, _rotorGain, _rotorGain2, _pistonGain, _propGain, _rasp;
        private double _color, _band, _edge, _second, _lowNoise, _fastNoise, _res1, _res2, _in1, _in2, _crackle;
        private double _lastLoad, _afterfire, _turboRpm;
        private bool _highGear;
        private bool _initialised;

        public double Left { get; }
        public double Right { get; }

        public Voice(EngineSoundData? data, double diameter, double pan, double ratedRpm, int index, int count,
            bool roarEnabled)
        {
            _data = data;
            _isJet = data is { IsJet: true };
            _isRocket = data is { IsRocket: true };
            _diameter = data is { DiameterM: > 0 } ? data.DiameterM : diameter;
            _ratedRpm = ratedRpm;
            _detune = count == 1 ? 1 : 1 + 0.006 * (index / (double)(count - 1) - 0.5);
            _random = unchecked(0x85EBCA77u + 0x9E3779B9u * (uint)index);
            _cycle = Wrap(0.381966 * index);
            _prop = Wrap(0.618034 * index);
            Left = Math.Sqrt(1 - pan);
            Right = Math.Sqrt(1 + pan);
            if (data is null || _isJet || _isRocket)
                return;

            (_soft, _hard) = BuildPulses(data);
            _hasRoar = roarEnabled && data.OutletCount > 0;
            if (_hasRoar)
            {
                _roarRandom = unchecked(0xC2B2AE35u + 0x85EBCA77u * (uint)index);
                _roarAreaScale = Math.Sqrt(OutletArea(data) / 0.012);
                _blowdown = data.Exhaust switch
                {
                    "stubs" => (data.Layout.StartsWith("radial", StringComparison.Ordinal)
                        || data.Layout.StartsWith("rotary", StringComparison.Ordinal)) ? 1.05 : 1.85,
                    "collector" => 0.55, "dampers" => 0.38, _ => 0.18,
                };
            }
            _size = Math.Clamp(Math.Sqrt(data.DisplacementL / 27), 0.65, 1.55);
            _exposedTwinRow = data.Layout is "radial14" or "radial18" && data.Exhaust == "stubs";
            var (formant, decay, exhaust) = data.Exhaust switch
            {
                "stubs" => (510.0, 0.0011, 0.48),
                "collector" => (245.0, 0.0026, 0.89),
                "dampers" => (185.0, 0.0034, 0.95),
                _ => (310.0, 0.0019, 0.77),
            };
            _exhaust = exhaust;
            double radius = Math.Exp(-1 / (Rate * decay));
            _resonance = 2 * radius * Math.Cos(Math.Tau * formant / (_size * Rate));
            _radius2 = radius * radius;
            _feed = 1 - radius;
        }

        public void Set(EngineSoundInput input, double speed, double altitude, double seconds)
        {
            double mix = _initialised ? 1 - Math.Exp(-22 * seconds) : 1;
            _rpm += (Math.Max(0, input.Rpm) * _detune - _rpm) * mix;
            _load += (Math.Clamp(input.Load, 0, 1) - _load) * mix;
            _burn += ((input.Burning ? 1 - 0.72 * Math.Clamp(input.Damage, 0, 1) : 0) - _burn) * mix;
            double revs = _rpm / 60;
            _shaftStep = revs / Rate;
            double doppler = input.DopplerRatio;
            bool hasDoppler = doppler != 1.0;
            if (hasDoppler)
            {
                doppler = Math.Clamp(doppler, 0.45, 2.0);
                _shaftStep *= doppler;
            }
            double running = Math.Clamp(_rpm / 500, 0, 1);
            if (_data is not { } d)
            {
                _propStep = Math.Max(10, revs * 3) / Rate;
                _cycleStep = Math.Max(15, revs * 6) / Rate;
                if (hasDoppler)
                {
                    _propStep *= doppler;
                    _cycleStep *= doppler;
                }
                _initialised = true;
                return;
            }

            if (_isRocket)
            {
                double chamber = _ratedRpm > 0 ? Math.Clamp(_rpm / _ratedRpm, 0, 1.05) : 0;
                // Rocket motors report chamber % (e.g. 0..100 for HWK 109-509A), so gate on chamber fraction,
                // not raw RPM / 400 (which silently capped Komet audio at ~25% amplitude).
                double active = Math.Clamp(chamber / 0.05, 0, 1);
                double pumpRevs = (_ratedRpm > 500.0 ? _rpm : chamber * 16000.0) / 60.0;
                _rotorStep = pumpRevs * 12.0 / Rate;
                if (hasDoppler)
                    _rotorStep *= doppler;
                _rotorGain = 0.0085 * active * chamber * _burn * Audible(_rotorStep);
                _rotorGain2 = 0.0;
                // Heavy low-mid combustion roar + supersonic shear crackle when burning; silent when gliding.
                _band = _burn * active * Math.Pow(chamber, 1.15) * (0.28 + 0.56 * _load);
                _initialised = true;
                return;
            }
            if (_isJet)
            {
                _rotorStep = revs * d.CompressorBlades / Rate;
                _rotorStep2 = revs * d.TurbineBlades / Rate;
                if (hasDoppler)
                {
                    _rotorStep *= doppler;
                    _rotorStep2 *= doppler;
                }
                _rotorGain = (0.017 + 0.038 * _load) * running * (0.35 + 0.65 * _burn)
                    * Audible(_rotorStep);
                _rotorGain2 = 0.018 * _burn * Audible(_rotorStep2);
                double exhaustVelocity = Math.Clamp(_rpm / _ratedRpm, 0, 1.15);
                // A steep, bounded source-pressure proxy, not a calibrated SPL law.
                _band = _burn * (0.024 + 0.39 * Math.Pow(exhaustVelocity, 4) * (0.32 + 0.68 * _load));
                _initialised = true;
                return;
            }

            _cycleStep = revs / (2 * Rate);
            _propStep = PropHz(_rpm, d.PropRatio, d.Blades) / Rate;
            if (hasDoppler)
            {
                _cycleStep *= doppler;
                _propStep *= doppler;
            }
            double soundSpeed = Math.Sqrt(401.9 * Math.Max(216.65, 288.15 - 0.0065 * altitude));
            if (_hasRoar)
            {
                _map += (Math.Max(0, input.ManifoldInHg) - _map) * mix;
                double ambientPa = 101325 * Math.Pow((soundSpeed * soundSpeed / 401.9) / 288.15, 5.256);
                double velocity = OutletVelocity(d, _rpm, _map, ambientPa);
                double peakHz = ExhaustPeakHz(velocity, d.OutletDiameterM);
                if (hasDoppler)
                    peakHz *= doppler;
                double hz = Math.Clamp(peakHz, 30, 0.18 * Rate);
                double warped = Math.Tan(Math.PI * hz / Rate);
                // Q = 0.5, then one pole above the hump to roll off fine scales.
                // Pre-compensate the band centre so the cascade peaks at the Strouhal frequency.
                const double tailRatio = 1.65;
                double centre = warped * Math.Sqrt(1 + 2 / (tailRatio * tailRatio));
                double pole = (1 - centre) / (1 + centre);
                _roarA1 = -2 * pole;
                _roarA2 = pole * pole;
                _roarB = (1 - _roarA2) / 2;
                _roarTailStep = tailRatio * warped / (1 + tailRatio * warped);
                _roarGain = _burn * _roarAreaScale * ExhaustGain(d.Exhaust, velocity, _load)
                    * Math.Sqrt(3 / _roarB); // Normalise the bandpass before the upper roll-off.
            }
            double mach = TipMach(_rpm, d.PropRatio, _diameter, speed, soundSpeed);
            _rasp = Math.Clamp((mach - 0.73) / 0.23, 0, 1);
            _propGain = running * (input.Feathered ? 0.115 : 1)
                * (0.064 + 0.14 * _load * _burn + 0.095 * _rasp);
            _pistonGain = _burn * running * _size * (0.14 + 0.36 * _load);
            _color = Math.Clamp(_load + _rasp * 0.2, 0, 1);
            // Rotating loading/thickness radiation need not favour the first blade order.
            _second = (_exposedTwinRow ? 1.24 : d.Exhaust == "stubs" ? 0.74 : 0.49) + 0.14 * _rasp;
            _band = _propGain * (0.14 + 0.56 * _rasp);
            _edge = _pistonGain * (d.Exhaust == "stubs" ? 0.24 : 0.13) * (0.25 + 0.75 * _load);

            if (_initialised && _lastLoad - input.Load > 0.20 && _rpm > 1150
                && input.Burning && d.Exhaust == "stubs")
                _afterfire = Math.Min(1, _afterfire + 0.85);
            _lastLoad += (_load - _lastLoad) * mix;

            double mechanicalRpm = 0;
            if (d.BoostRatios.Length > 0)
            {
                double ratio = d.BoostRatios[0];
                if (d.BoostRatios.Length == 2)
                {
                    if (d.BoostDrive == "fluid")
                        ratio += (d.BoostRatios[1] - ratio) * Math.Clamp(altitude / 6000, 0, 1);
                    else
                    {
                        double shift = input.ShiftM > 0 ? input.ShiftM : d.ShiftM;
                        _highGear = _initialised
                            ? altitude > shift + (_highGear ? -70 : 70) : altitude >= shift;
                        if (_highGear)
                            ratio = d.BoostRatios[1];
                    }
                }
                mechanicalRpm = _rpm * ratio;
            }
            _rotorStep = RotorHz(mechanicalRpm, d.BoostVanes) / Rate;
            if (hasDoppler)
                _rotorStep *= doppler;
            _rotorGain = running * (0.003 + 0.019 * _load * _burn) * Audible(_rotorStep)
                * (d.BoostStages == 2 ? 1.2 : 1);
            double turboDemand = Math.Clamp(0.11 + _load * (0.67 + 0.22 * altitude / 6500), 0, 1);
            double turboTarget = d.TurboMaxRpm * turboDemand * _burn;
            _turboRpm += (turboTarget - _turboRpm) * (_initialised ? 1 - Math.Exp(-2.8 * seconds) : 1);
            _rotorStep2 = RotorHz(_turboRpm, d.BoostVanes) / Rate;
            if (hasDoppler)
                _rotorStep2 *= doppler;
            _rotorGain2 = (_turboRpm / 30_000) * (0.004 + 0.018 * _load) * Audible(_rotorStep2);
            _initialised = true;
        }

        public double Next(double inside)
        {
            if (!_initialised)
                return 0;
            double white = Noise(ref _random);
            _lowNoise += 0.038 * (white - _lowNoise);
            _fastNoise += (_isJet ? 0.19 : _isRocket ? 0.34 : 0.39) * (white - _fastNoise);
            double noiseBand = _fastNoise - _lowNoise;
            if (_data is null)
            {
                _prop = Wrap(_prop + _propStep);
                _cycle = Wrap(_cycle + _cycleStep);
                return (0.55 * Sin(_prop) + 0.22 * Sin(2 * _prop)
                    + _burn * (0.20 * Sin(_cycle) + 0.08 * Sin(2 * _cycle))) * (0.04 + 0.24 * _load);
            }

            _rotor = Wrap(_rotor + _rotorStep);
            _rotor2 = Wrap(_rotor2 + _rotorStep2);
            _shaft = Wrap(_shaft + _shaftStep);
            double whine = _rotorGain * Sin(_rotor) + _rotorGain2 * Sin(_rotor2);
            if (_isRocket)
            {
                double rumble = 1.65 * _lowNoise;
                double crackle = 0.92 * noiseBand + 0.18 * white * Math.Abs(noiseBand);
                return whine * 0.65 + _band * (rumble + crackle);
            }
            if (_isJet)
            {
                return whine * (0.91 + 0.09 * Sin(_shaft))
                    + _band * (1.45 * _lowNoise + 0.68 * noiseBand);
            }

            _cycle = Wrap(_cycle + _cycleStep);
            _prop = Wrap(_prop + _propStep);
            double soft = Lookup(_soft!, _cycle);
            double hard = Lookup(_hard!, _cycle);
            double pulse = soft + _color * (hard - soft);
            pulse *= _pistonGain * (1 + _load * 0.04 * white);
            _afterfire *= 0.99990;
            if (_afterfire > 0.035 && white > 0.9985)
                _crackle += _afterfire * 0.17 * _burn;
            _crackle *= 0.87;
            pulse += _crackle;
            double resonated = (pulse - _in2) * _feed + _resonance * _res1 - _radius2 * _res2;
            _in2 = _in1;
            _in1 = pulse;
            _res2 = _res1;
            _res1 = resonated;
            double p1 = Lookup(Sine, _prop);
            double twoCos = 2 * Sin(_prop + 0.25);
            double p2 = twoCos * p1;
            double p3 = twoCos * p2 - p1;
            double p4 = twoCos * p3 - p2;
            double p5 = twoCos * p4 - p3;
            double prop = p1 + _second * p2 + (0.16 + 0.30 * _rasp) * p3
                + (0.25 * _second + 0.16 * _rasp) * p4 + 0.13 * _rasp * p5;
            double tone = _propGain * prop + (1 - _exhaust) * pulse + 0.24 * _exhaust * resonated
                + _band * noiseBand * (0.88 + 0.12 * p1)
                + _edge * (0.75 * noiseBand + 0.21 * white) * (0.65 + Math.Abs(pulse)) + whine;
            if (!_hasRoar)
                return tone;

            double drive = _roarB * Noise(ref _roarRandom);
            double band = drive + _roarZ1;
            _roarZ1 = _roarZ2 - _roarA1 * band;
            _roarZ2 = -drive - _roarA2 * band;
            double coloured = _roarTail + _roarTailStep * (band - _roarTail);
            _roarTail = 2 * coloured - _roarTail;
            // The same per-cylinder blowdown timing as the tonal pulse; the cabin path
            // then low-passes this mix, with less direct exhaust reaching it in the first place.
            return tone + coloured * _roarGain * (1 + _blowdown * hard) * (1 - 0.62 * inside);
        }

        private static (float[], float[]) BuildPulses(EngineSoundData d)
        {
            var soft = new float[TableSize + 1];
            var hard = new float[TableSize + 1];
            bool radial = d.Layout.StartsWith("radial", StringComparison.Ordinal);
            int rows = d.Layout is "radial14" or "radial18" or "v12" ? 2 : d.Layout == "h24" ? 4 : 1;
            int perRow = d.Cylinders / rows;
            double phase = 0;
            for (int eventIndex = 0; eventIndex < d.Cylinders; eventIndex++)
            {
                int row = eventIndex % rows;
                int station = eventIndex / rows;
                if (d.FiringOrder is { } order)
                {
                    row = (order[eventIndex] - 1) / perRow;
                    station = (order[eventIndex] - 1) % perRow;
                }
                else if (radial)
                    station = (2 * station + row) % perRow;

                double azimuth = Math.Tau * station / perRow;
                double gain = radial
                    ? (0.82 + 0.24 * Math.Cos(azimuth) + 0.10 * Math.Cos(2 * azimuth)) * (row == 0 ? 1.13 : 0.77)
                    : (1 - 0.17 * row / Math.Max(1, rows - 1.0)) * (1 - 0.18 * station / Math.Max(1, perRow - 1.0));
                if (d.Layout == "h24")
                    gain *= 0.65;
                double width = (0.8 + 0.17 * row + 0.09 * station / perRow) / d.Cylinders;
                AddPulse(soft, phase, gain, width * 0.31);
                AddPulse(hard, phase, gain, width * 0.16);
                phase += (d.FiringIntervalsDeg?[eventIndex] ?? (720.0 / d.Cylinders)) / 720;
            }
            Centre(soft);
            Centre(hard);
            return (soft, hard);
        }

        private static void AddPulse(float[] table, double phase, double gain, double width)
        {
            for (int i = 0; i < TableSize; i++)
            {
                double x = Wrap(i / (double)TableSize - phase) / width;
                // Smooth attack; the narrowest authored pulse has negligible energy at Nyquist.
                table[i] += (float)(gain * 5.0 * x * x * Math.Exp(-1.8 * x));
            }
        }

        private static void Centre(float[] table)
        {
            double mean = 0;
            for (int i = 0; i < TableSize; i++)
                mean += table[i];
            for (int i = 0; i < TableSize; i++)
                table[i] -= (float)(mean / TableSize);
            table[TableSize] = table[0];
        }
    }

    private static float[] BuildSine()
    {
        var result = new float[TableSize + 1];
        for (int i = 0; i < TableSize; i++)
            result[i] = (float)Math.Sin(Math.Tau * i / TableSize);
        return result;
    }

    private static double Lookup(float[] table, double phase)
    {
        double offset = phase * TableSize;
        int index = (int)offset;
        return table[index] + (offset - index) * (table[index + 1] - table[index]);
    }

    private static double Sin(double phase) => Lookup(Sine, Wrap(phase));
    private static double Wrap(double phase) => phase - Math.Floor(phase);
    private static double LowPass(double hz) => 1 - Math.Exp(-Math.Tau * hz / Rate);
    private static double Audible(double step) => Math.Clamp((0.46 - step) * 20, 0, 1);

    private static double Noise(ref uint seed)
    {
        seed ^= seed << 13;
        seed ^= seed >> 17;
        seed ^= seed << 5;
        return seed * (2.0 / uint.MaxValue) - 1;
    }
}
