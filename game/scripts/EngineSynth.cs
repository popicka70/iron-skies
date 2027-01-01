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
    private const double InvRate = 1.0 / Rate;
    private const int TableSize = 2048;
    private static readonly float[] Sine = BuildSine();
    private static readonly double CockpitFilter = LowPass(680);
    private static readonly double Cabin2PoleAlpha = LowPass(560);
    private static readonly double CabinBodyHiAlpha = LowPass(250);
    private static readonly double CabinBodyLoAlpha = LowPass(68);
    private static readonly double DcBlockAlpha = 1.0 / (1.0 + Math.Tau * 24.0 * InvRate);

    private readonly Voice[] _voices;
    private readonly double _level;
    private readonly bool _limitRoarMix;
    private readonly bool _realisticV2;
    private uint _random = 0x9E3779B9u;
    private double _wind, _windGain, _cabinL, _cabinR, _cabinL2, _cabinR2, _cabinBodyL, _cabinBodyR, _cabinBodyLoL, _cabinBodyLoR, _inside;

    public EngineSynth(EngineSoundData?[] data, double[] diameters, double[] pans, double[] ratedRpms,
        bool roarEnabled = true)
        : this(data, diameters, pans, ratedRpms, roarEnabled, realisticV2: roarEnabled)
    {
    }

    internal EngineSynth(EngineSoundData?[] data, double[] diameters, double[] pans, double[] ratedRpms,
        bool roarEnabled, bool realisticV2)
    {
        _realisticV2 = realisticV2;
        _voices = new Voice[data.Length];
        _level = 0.64 / Math.Sqrt(data.Length);
        for (int i = 0; i < data.Length; i++)
        {
            _voices[i] = new Voice(data[i], diameters[i], pans[i], ratedRpms[i], i, data.Length, roarEnabled, realisticV2);
            _limitRoarMix |= (roarEnabled || realisticV2) && data[i] is { IsRocket: false };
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
        if (_realisticV2)
        {
            // Two-pole (-12 dB/oct) enclosed-canopy barrier + warm firewall/fuselage conduction (68-250 Hz).
            _cabinL += Cabin2PoleAlpha * (l - _cabinL);
            _cabinL2 += Cabin2PoleAlpha * (_cabinL - _cabinL2);
            _cabinR += Cabin2PoleAlpha * (r - _cabinR);
            _cabinR2 += Cabin2PoleAlpha * (_cabinR - _cabinR2);
            _cabinBodyL += CabinBodyHiAlpha * (l - _cabinBodyL);
            _cabinBodyLoL += CabinBodyLoAlpha * (_cabinBodyL - _cabinBodyLoL);
            _cabinBodyR += CabinBodyHiAlpha * (r - _cabinBodyR);
            _cabinBodyLoR += CabinBodyLoAlpha * (_cabinBodyR - _cabinBodyLoR);
            double insideL = _cabinL2 * 0.72 + (_cabinBodyL - _cabinBodyLoL) * 0.34 + l * 0.11;
            double insideR = _cabinR2 * 0.72 + (_cabinBodyR - _cabinBodyLoR) * 0.34 + r * 0.11;
            l += _inside * (insideL - l);
            r += _inside * (insideR - r);
        }
        else
        {
            _cabinL += CockpitFilter * (l - _cabinL);
            _cabinR += CockpitFilter * (r - _cabinR);
            l += _inside * (0.7 * _cabinL - 0.87 * l);
            r += _inside * (0.7 * _cabinR - 0.87 * r);
        }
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

    private static double FastTanh(double x)
    {
        if (x > 3.0) return 1.0;
        if (x < -3.0) return -1.0;
        double x2 = x * x;
        return x * (27.0 + x2) / (27.0 + 9.0 * x2);
    }

    private sealed class Voice
    {
        private readonly EngineSoundData? _data;
        private readonly float[]? _soft, _hard, _blow;
        private readonly double _diameter, _ratedRpm, _detune, _size, _exhaust, _resonance, _radius2, _feed;
        private readonly bool _exposedTwinRow, _isJet, _isRocket, _isRadial, _isRotary, _isInline, _isV12, _isH24, _isInvertedV12;
        private readonly bool _hasRoar, _realisticV2, _multiEngine;
        private readonly double _blowdown, _roarAreaScale, _dispersionScale, _exhaustOpenness;
        private readonly double _throatLpAlpha, _throatHpAlpha, _throatGain, _throatNorm;
        private readonly double _tipBandLpAlpha, _tipBandHpAlpha, _tipBandScale, _tipNorm;
        private readonly double _tonalLpAlpha, _tonalLevel;
        private readonly double _subOrderA, _subOrderB, _subMix;
        private uint _random;
        private uint _roarRandom;
        private double _map, _roarB, _roarA1, _roarA2, _roarZ1, _roarZ2, _roarGain;
        private double _roarTail, _roarTail2, _roarTailStep;
        private double _cycle, _prop, _rotor, _rotor2, _shaft;
        private double _cycleStep, _propStep, _rotorStep, _rotorStep2, _shaftStep;
        private double _rpm, _load, _burn, _rotorGain, _rotorGain2, _pistonGain, _propGain, _rasp, _idleFrac, _tipMachScale = 1.0;
        private double _color, _band, _edge, _second, _lowNoise, _fastNoise, _res1, _res2, _in1, _in2, _crackle;
        private double _lastLoad, _afterfire, _turboRpm;
        private bool _highGear;
        private bool _initialised;

        // V2 physical engine states (zero allocation; bypassed when _realisticV2 == false).
        private int _lastSector = -1;
        private double _cylGain = 1.0, _cylGainTarget = 1.0;
        private double _cylPop;
        private double _rpmWander, _turbJitter, _turbMod;
        private double _tonalLp1, _tonalLp2;
        private double _throatLp1, _throatLp2, _throatHp;
        private double _tipLp1, _tipLp2, _tipLp3, _tipHp;
        private double _roarSkirtLp;
        private double _dcPrevX, _dcPrevY;
        private double _whineMod;
        private double _jetLow1, _jetLow2, _jetMid1, _jetMid2, _jetMidHp, _jetBillow1, _jetBillow2, _jetHiCut;
        private double _jetLowAlpha, _jetMidAlpha, _jetMidHpAlpha, _jetBillowGain, _jetMidGain;

        public double Left { get; }
        public double Right { get; }

        public Voice(EngineSoundData? data, double diameter, double pan, double ratedRpm, int index, int count,
            bool roarEnabled, bool realisticV2)
        {
            _data = data;
            _realisticV2 = realisticV2;
            _multiEngine = count > 1;
            _isJet = data is { IsJet: true };
            _isRocket = data is { IsRocket: true };
            _diameter = data is { DiameterM: > 0 } ? data.DiameterM : diameter;
            _ratedRpm = ratedRpm;
            _detune = count == 1 ? 1 : 1 + 0.006 * (index / (double)(count - 1) - 0.5);
            _random = unchecked(0x85EBCA77u + 0x9E3779B9u * (uint)index);
            _roarRandom = unchecked(0xC2B2AE35u + 0x85EBCA77u * (uint)index);
            _cycle = Wrap(0.381966 * index);
            _prop = Wrap(0.618034 * index);
            Left = Math.Sqrt(1 - pan);
            Right = Math.Sqrt(1 + pan);
            if (data is null || _isJet || _isRocket)
            {
                _jetLowAlpha = LowPass(260);
                _jetMidAlpha = LowPass(1250);
                _jetMidHpAlpha = LowPass(340);
                return;
            }

            (_soft, _hard, _blow) = BuildPulses(data, realisticV2);
            _hasRoar = roarEnabled && data.OutletCount > 0;
            _isRadial = data.Layout.StartsWith("radial", StringComparison.Ordinal);
            _isRotary = data.Layout.StartsWith("rotary", StringComparison.Ordinal);
            _isInline = data.Layout == "inline";
            _isV12 = data.Layout == "v12";
            _isH24 = data.Layout == "h24";
            _isInvertedV12 = _isV12 && (data.BoostDrive == "fluid" || (data.DisplacementL >= 34.0 && data.Blades <= 3));

            if (_hasRoar)
            {
                _roarAreaScale = Math.Sqrt(OutletArea(data) / 0.012);
                _blowdown = data.Exhaust switch
                {
                    "stubs" => (_isRadial || _isRotary) ? 1.05 : 1.85,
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

            // Real-world acoustic crossover calibrated from 24 recordings:
            // - Below ~360-480 Hz: warm, coherent tonal firing + prop loading body (2-pole LP strips kazoo buzz).
            // - 260-1,100 Hz: cylinder-blowdown-chopped throaty exhaust turbulence (85-98% broadband!).
            // - 700-3,200 Hz: Strouhal exhaust jet + blade-pass-chopped propeller aerodynamic rip (96-99% broadband!).
            _exhaustOpenness = data.Exhaust switch
            {
                "stubs" => 1.0,
                "collector" => 0.65,
                "dampers" => 0.48,
                _ => 0.44, // turbo
            };
            _dispersionScale = _isRotary ? 1.48 : _isRadial ? 1.24 : _isInline ? 1.08 : _isH24 ? 0.86 : 1.00;

            double tonalCutHz, throatLoHz, throatHiHz, tipLoHz, tipHiHz;
            if (_isRotary)
            {
                tonalCutHz = 390.0; _tonalLevel = 0.72;
                throatLoHz = 250.0; throatHiHz = 1100.0; _throatGain = 0.46;
                tipLoHz = 900.0; tipHiHz = 2400.0; _tipBandScale = 0.36;
                _subOrderA = 1.0; _subOrderB = 1.5; _subMix = 0.36;
            }
            else if (_isRadial)
            {
                bool openStubs = data.Exhaust == "stubs";
                bool turbo = data.Exhaust == "turbo";
                bool radial18 = data.Layout == "radial18";
                tonalCutHz = openStubs ? (radial18 ? 470.0 : 380.0) : (radial18 ? 420.0 : 330.0);
                _tonalLevel = _exposedTwinRow ? 0.58 : (turbo ? 0.70 : 0.76);
                throatLoHz = openStubs ? 175.0 : 155.0;
                throatHiHz = openStubs ? (_exposedTwinRow ? 980.0 : 720.0) : (turbo ? 640.0 : 540.0);
                _throatGain = openStubs ? (_exposedTwinRow ? 0.48 : 0.44) : (turbo ? 0.32 : 0.34);
                tipLoHz = _exposedTwinRow ? 1050.0 : (turbo ? 1000.0 : 780.0);
                tipHiHz = _exposedTwinRow ? 2950.0 : (turbo ? 2600.0 : 1950.0);
                _tipBandScale = _exposedTwinRow ? 0.76 : (turbo ? 0.56 : (openStubs ? 0.30 : 0.24));
                bool twinRow = data.Layout is "radial14" or "radial18";
                _subOrderA = twinRow ? 1.0 : 0.5;
                _subOrderB = twinRow ? 3.5 : 1.5;
                _subMix = twinRow ? 0.28 : 0.36;
            }
            else if (_isH24)
            {
                tonalCutHz = 460.0; _tonalLevel = 0.70;
                throatLoHz = 280.0; throatHiHz = 1200.0; _throatGain = 0.45;
                tipLoHz = 1050.0; tipHiHz = 2800.0; _tipBandScale = 0.46;
                _subOrderA = 2.0; _subOrderB = 3.0; _subMix = 0.18;
            }
            else if (_isInline)
            {
                tonalCutHz = 360.0; _tonalLevel = 0.76;
                throatLoHz = 200.0; throatHiHz = 780.0; _throatGain = 0.36;
                tipLoHz = 720.0; tipHiHz = 1900.0; _tipBandScale = 0.24;
                _subOrderA = 1.5; _subOrderB = 3.0; _subMix = 0.26;
            }
            else // V12 (Merlin / Packard / Griffon / Allison / DB 605 / Jumo 211 / Jumo 213)
            {
                bool openStubs = data.Exhaust == "stubs";
                tonalCutHz = openStubs ? (_isInvertedV12 ? 375.0 : 385.0) : 315.0;
                _tonalLevel = openStubs ? (_isInvertedV12 ? 0.74 : 0.64) : 0.76;
                throatLoHz = _isInvertedV12 ? 205.0 : 245.0;
                throatHiHz = openStubs ? (_isInvertedV12 ? 920.0 : 1150.0) : 640.0;
                _throatGain = openStubs ? (_isInvertedV12 ? 0.50 : 0.52) : 0.32;
                tipLoHz = _isInvertedV12 ? 800.0 : 980.0;
                tipHiHz = openStubs ? (_isInvertedV12 ? 1850.0 : 2400.0) : 1550.0;
                _tipBandScale = openStubs ? (_isInvertedV12 ? 0.28 : 0.52) : 0.24;
                _subOrderA = 1.5; _subOrderB = 3.0; _subMix = _isInvertedV12 ? 0.24 : 0.18;
            }

            _tonalLpAlpha = LowPass(tonalCutHz);
            _throatLpAlpha = LowPass(throatHiHz);
            _throatHpAlpha = LowPass(throatLoHz);
            _throatNorm = Math.Sqrt((Rate * 0.5) / Math.Max(150.0, throatHiHz - throatLoHz)) * 1.35;
            _tipBandLpAlpha = LowPass(tipHiHz);
            _tipBandHpAlpha = LowPass(tipLoHz);
            _tipNorm = Math.Sqrt((Rate * 0.5) / Math.Max(300.0, tipHiHz - tipLoHz)) * 1.48;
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
                double active = Math.Clamp(chamber / 0.05, 0, 1);
                double pumpRevs = (_ratedRpm > 500.0 ? _rpm : chamber * 16000.0) / 60.0;
                _rotorStep = pumpRevs * 12.0 / Rate;
                if (hasDoppler)
                    _rotorStep *= doppler;
                _rotorGain = 0.0085 * active * chamber * _burn * Audible(_rotorStep);
                _rotorGain2 = 0.0;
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
                double exhaustVelocity = Math.Clamp(_rpm / _ratedRpm, 0, 1.15);
                if (_realisticV2)
                {
                    _rotorGain = (0.011 + 0.022 * _load) * running * (0.45 + 0.55 * _burn) * Audible(_rotorStep);
                    _rotorGain2 = 0.010 * _burn * Audible(_rotorStep2);
                    double v2 = exhaustVelocity * exhaustVelocity;
                    double v3 = v2 * exhaustVelocity;
                    _jetLowAlpha = LowPass((160.0 + 240.0 * exhaustVelocity) * (hasDoppler ? doppler : 1.0));
                    _jetMidAlpha = LowPass((720.0 + 1350.0 * exhaustVelocity + 320.0 * _load) * (hasDoppler ? doppler : 1.0));
                    _jetMidHpAlpha = LowPass((260.0 + 240.0 * exhaustVelocity) * (hasDoppler ? doppler : 1.0));
                    _jetBillowGain = _burn * (0.045 + 0.52 * v3 * (0.38 + 0.62 * _load));
                    _jetMidGain = _burn * (0.032 + 0.44 * v2 * exhaustVelocity * (0.30 + 0.70 * _load));
                    _band = _burn * (0.024 + 0.39 * v2 * v2 * (0.32 + 0.68 * _load));
                }
                else
                {
                    _rotorGain = (0.017 + 0.038 * _load) * running * (0.35 + 0.65 * _burn)
                        * Audible(_rotorStep);
                    _rotorGain2 = 0.018 * _burn * Audible(_rotorStep2);
                    _band = _burn * (0.024 + 0.39 * Math.Pow(exhaustVelocity, 4) * (0.32 + 0.68 * _load));
                }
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
                double tailRatio = _realisticV2 ? 1.45 : 1.65;
                double centre = warped * Math.Sqrt(1 + 2 / (tailRatio * tailRatio));
                double pole = (1 - centre) / (1 + centre);
                _roarA1 = -2 * pole;
                _roarA2 = pole * pole;
                _roarB = (1 - _roarA2) / 2;
                _roarTailStep = tailRatio * warped / (1 + tailRatio * warped);
                double roarNorm = _realisticV2 ? 1.05 : 1.0;
                _roarGain = _burn * _roarAreaScale * ExhaustGain(d.Exhaust, velocity, _load)
                    * Math.Sqrt(3 / _roarB) * roarNorm;
            }
            double mach = TipMach(_rpm, d.PropRatio, _diameter, speed, soundSpeed);
            _rasp = _realisticV2
                ? Math.Clamp((mach - 0.56) / 0.36, 0, 1)
                : Math.Clamp((mach - 0.73) / 0.23, 0, 1);
            _tipMachScale = Math.Clamp((mach - 0.65) / 0.10, 0.18, 1.0);
            _idleFrac = 1.0 - Math.Clamp((_rpm - 650.0) / 1350.0, 0.0, 1.0);
            _propGain = running * (input.Feathered ? 0.115 : 1)
                * (_realisticV2
                    ? (0.048 + 0.118 * _load * _burn + 0.088 * _rasp)
                    : (0.064 + 0.14 * _load * _burn + 0.095 * _rasp));
            _pistonGain = _burn * running * _size * (_realisticV2 ? (0.16 + 0.38 * _load) : (0.14 + 0.36 * _load));
            _color = Math.Clamp(_load + _rasp * 0.2, 0, 1);
            _second = (_exposedTwinRow ? 1.24 : d.Exhaust == "stubs" ? 0.74 : 0.49) + 0.14 * _rasp;
            _band = _propGain * (_realisticV2 ? (0.28 + 0.78 * _rasp) : (0.14 + 0.56 * _rasp));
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

            if (_isRocket)
            {
                double whineR = _rotorGain * Sin(_rotor) + _rotorGain2 * Sin(_rotor2);
                double rumble = 1.65 * _lowNoise;
                double crackle = 0.92 * noiseBand + 0.18 * white * Math.Abs(noiseBand);
                return whineR * 0.65 + _band * (rumble + crackle);
            }

            if (_isJet)
            {
                if (!_realisticV2)
                {
                    double legacyWhine = _rotorGain * Sin(_rotor) + _rotorGain2 * Sin(_rotor2);
                    return legacyWhine * (0.91 + 0.09 * Sin(_shaft))
                        + _band * (1.45 * _lowNoise + 0.68 * noiseBand);
                }

                double jNoise = Noise(ref _roarRandom);
                _jetBillow1 += 0.0009 * (jNoise - _jetBillow1);
                _jetBillow2 += 0.0028 * (white - _jetBillow2);
                double billowEnv = 1.0 + 1.35 * _jetBillow1 + 0.65 * _jetBillow2;

                _jetLow1 += _jetLowAlpha * (white - _jetLow1);
                _jetLow2 += _jetLowAlpha * (_jetLow1 - _jetLow2);

                _jetMid1 += _jetMidAlpha * (jNoise - _jetMid1);
                _jetMid2 += _jetMidAlpha * (_jetMid1 - _jetMid2);
                _jetMidHp += _jetMidHpAlpha * (_jetMid2 - _jetMidHp);
                double midRoar = _jetMid2 - _jetMidHp;

                double rawJet = (_jetLow2 * 1.65 * _jetBillowGain + midRoar * 1.45 * _jetMidGain) * billowEnv;
                _jetHiCut += 0.36 * (rawJet - _jetHiCut);
                double jetRoar = FastTanh(_jetHiCut * 1.35) * 0.78;

                _whineMod += 0.004 * (jNoise - _whineMod);
                double compMod = 0.88 + 0.12 * Sin(_shaft) + 0.25 * _whineMod;
                double whineJ = _rotorGain * (Sin(_rotor) * 0.80 + Sin(2.0 * _rotor) * 0.20) * compMod
                    + _rotorGain2 * Sin(_rotor2) * (0.90 + 0.10 * Sin(_shaft));
                return jetRoar + whineJ;
            }

            if (!_realisticV2)
            {
                return NextPistonLegacy0020(white, noiseBand, inside);
            }

            return NextPistonRealisticV2(white, inside);
        }

        private double NextPistonLegacy0020(double white, double noiseBand, double inside)
        {
            double whine = _rotorGain * Sin(_rotor) + _rotorGain2 * Sin(_rotor2);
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
            return tone + coloured * _roarGain * (1 + _blowdown * hard) * (1 - 0.62 * inside);
        }

        private double NextPistonRealisticV2(double white, double inside)
        {
            double rNoise = Noise(ref _roarRandom);

            // 1. Governed steady pitch with subtle multi-engine organic drift & idle roughness
            // (real constant-speed governors eliminate pitch wow while combustion pressure fluctuates).
            _rpmWander += 0.00014 * (white - _rpmWander);
            _turbJitter += 0.0055 * (rNoise - _turbJitter);
            double wanderDepth = (_multiEngine ? 0.0022 : 0.0003) + 0.0085 * _idleFrac;
            double phaseWarp = 1.0 + _rpmWander * wanderDepth + _turbJitter * (0.0055 * _idleFrac);

            _cycle = Wrap(_cycle + _cycleStep * phaseWarp);
            _prop = Wrap(_prop + _propStep * (1.0 + _rpmWander * (_multiEngine ? 0.0020 : 0.0003)));

            // 2. Per-cylinder stochastic IMEP combustion dispersion (each cylinder firing varies).
            int cyls = _data!.Cylinders;
            int sector = (int)(_cycle * cyls);
            if (sector != _lastSector)
            {
                _lastSector = sector;
                double disp = (0.14 + 0.34 * _idleFrac) * _dispersionScale;
                double n1 = Noise(ref _roarRandom);
                _cylGainTarget = Math.Clamp(1.0 + disp * n1, 0.32, 1.78);
                if (_idleFrac > 0.28 && _exhaustOpenness > 0.8 && n1 > 0.58)
                {
                    _cylPop = Math.Min(0.85, _cylPop + 0.42 * _idleFrac * _burn);
                }
            }
            _cylGain += 0.025 * (_cylGainTarget - _cylGain);
            _cylPop *= 0.993;

            // 3. LOW-END COHERENT TONAL CORE (40-400 Hz ONLY, matching real recordings' 65-90% tonal floor
            //    below 250 Hz while stripping ALL kazoo/harmonium periodic buzz above 500 Hz!).
            double soft = Lookup(_soft!, _cycle);
            double hard = Lookup(_hard!, _cycle);
            double blow = Lookup(_blow!, _cycle); // unipolar [0..1] valve-blowdown gate
            double combPulse = (soft + _color * 0.40 * (hard - soft)) * _cylGain;

            double subA = Sin(Wrap(_shaft * _subOrderA));
            double subB = Sin(Wrap(_shaft * _subOrderB));
            double subBody = (0.62 * subA + 0.38 * subB) * _subMix * (0.55 + 0.45 * _cylGain);

            _afterfire *= 0.99990;
            if (_afterfire > 0.035 && white > 0.9985)
                _crackle += _afterfire * 0.22 * _burn;
            _crackle *= 0.88;

            double p1 = Lookup(Sine, _prop);
            double twoCos = 2.0 * Sin(_prop + 0.25);
            double p2 = twoCos * p1;
            double p3 = twoCos * p2 - p1;
            double p4 = twoCos * p3 - p2;

            // Real recordings show 2x prop often matches or exceeds 1x prop, with warm 3x/4x loading.
            double w1 = _isRadial ? 0.56 : 0.30;
            double w2 = _exposedTwinRow ? 1.00 : (_isRadial ? 0.90 : 0.98);
            double w3 = 0.42 + 0.24 * _load + 0.16 * _rasp;
            double w4 = 0.18 + 0.16 * _load + 0.18 * _rasp;
            double propLow = (w1 * p1 + w2 * p2 + w3 * p3 + w4 * p4) * _propGain;

            // 2-pole low-pass on the tonal combustion+prop body removes synthetic periodic buzz > 500 Hz!
            double tonalRaw = propLow + (combPulse * 0.68 + subBody * 0.37 + _cylPop * blow) * _pistonGain;
            _tonalLp1 += _tonalLpAlpha * (tonalRaw - _tonalLp1);
            _tonalLp2 += _tonalLpAlpha * (_tonalLp1 - _tonalLp2);
            double tonalCore = FastTanh(_tonalLp2 * 1.35) * _tonalLevel;

            // 4. MID-BAND PULSED EXHAUST THROATY GROWL (180-1,150 Hz: 85-98% TURBULENT BROADBAND,
            //    RMS-normalized and chopped tightly by cylinder blowdown pulses so it roars naturally!).
            double nThroat = 0.65 * white + 0.35 * rNoise;
            _throatLp1 += _throatLpAlpha * (nThroat - _throatLp1);
            _throatLp2 += _throatLpAlpha * (_throatLp1 - _throatLp2);
            _throatHp += _throatHpAlpha * (_throatLp2 - _throatHp);
            double throatNoise = (_throatLp2 - _throatHp) * _throatNorm;
            double openChopFloor = _exhaustOpenness > 0.8 ? 0.18 : 0.34;
            double chopGate = (openChopFloor + (1.0 - openChopFloor) * blow * _cylGain) * (0.85 + 0.15 * p2);
            double throatEnv = _pistonGain * 0.98 + _propGain * 0.54;
            double throatGrowl = throatNoise * _throatGain * throatEnv * chopGate * (1.0 - 0.35 * inside);

            // 5. HIGH-MID PROPELLER BLADE-TIP & EXHAUST AERODYNAMIC RIP (800-3,100 Hz: 96-99% TURBULENT,
            //    3-pole (-18 dB/oct) upper skirt kills 4-10 kHz white-noise hiss; rises strongly with
            //    power load and blade tip Mach so low-power ground runups stay warm and deep).
            _tipLp1 += _tipBandLpAlpha * (rNoise - _tipLp1);
            _tipLp2 += _tipBandLpAlpha * (_tipLp1 - _tipLp2);
            _tipLp3 += _tipBandLpAlpha * (_tipLp2 - _tipLp3);
            _tipHp += _tipBandHpAlpha * (_tipLp3 - _tipHp);
            double tipNoise = (_tipLp3 - _tipHp) * _tipNorm;
            double propChop = 0.54 + 0.30 * Math.Abs(p1) + 0.16 * blow;
            double powerGate = _load * (0.28 + 0.72 * _load);
            double tipEnv = (_propGain * (0.16 + 1.35 * powerGate + 1.15 * _rasp)
                + _pistonGain * 0.26 * _exhaustOpenness * powerGate) * _tipMachScale;
            double tipRip = tipNoise * _tipBandScale * tipEnv * propChop * (1.0 - 0.66 * inside);

            // 6. STROUHAL EXHAUST GAS JET ROAR (flow-driven by OutletVelocity/Diameter, steeply rolled off
            //    with 3-pole upper skirt so 4-10 kHz stays clean like real recordings).
            double gasRoar = 0.0;
            if (_hasRoar && _burn > 1e-4)
            {
                double drive = _roarB * rNoise;
                double band = drive + _roarZ1;
                _roarZ1 = _roarZ2 - _roarA1 * band;
                _roarZ2 = -drive - _roarA2 * band;
                double t1 = _roarTail + _roarTailStep * (band - _roarTail);
                _roarTail = 2 * t1 - _roarTail;
                _roarTail2 += _roarTailStep * (t1 - _roarTail2);
                _roarSkirtLp += 0.38 * (_roarTail2 - _roarSkirtLp); // clean HF skirt above ~2.7 kHz
                double jetGate = openChopFloor + (1.0 - openChopFloor) * blow * _cylGain;
                gasRoar = _roarSkirtLp * _roarGain * jetGate * (1.0 - 0.62 * inside);
            }

            // 7. Glue tonal body + pulsed exhaust turbulence gently through asymmetric air saturation + DC block.
            double bodyMix = tonalCore + throatGrowl + gasRoar * 0.92 + tipRip + _crackle;
            double glued = FastTanh((bodyMix + 0.12 * bodyMix * bodyMix) * 1.08);
            double gluedDc = DcBlockAlpha * (_dcPrevY + glued - _dcPrevX);
            _dcPrevX = glued;
            _dcPrevY = gluedDc;

            // 8. Organic, lightly turbulence-modulated mechanical supercharger & turbo whine.
            _turbMod += 0.0045 * (rNoise - _turbMod);
            double whineEnv = 0.88 + 0.12 * Sin(_shaft) + 0.22 * _turbMod;
            double whine = (_rotorGain * 1.95 * Sin(_rotor) + _rotorGain2 * 1.25 * Sin(_rotor2)) * whineEnv;

            return gluedDc * 0.92 + whine;
        }

        private static (float[], float[], float[]) BuildPulses(EngineSoundData d, bool includeRotaryRadial)
        {
            var soft = new float[TableSize + 1];
            var hard = new float[TableSize + 1];
            var blow = new float[TableSize + 1];
            bool radial = d.Layout.StartsWith("radial", StringComparison.Ordinal)
                || (includeRotaryRadial && d.Layout.StartsWith("rotary", StringComparison.Ordinal));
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
                AddPulse(blow, phase, gain, width * 0.24);
                phase += (d.FiringIntervalsDeg?[eventIndex] ?? (720.0 / d.Cylinders)) / 720;
            }
            Centre(soft);
            Centre(hard);
            NormalizeUnipolar(blow);
            return (soft, hard, blow);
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

        private static void NormalizeUnipolar(float[] table)
        {
            float max = 1e-6f;
            for (int i = 0; i < TableSize; i++)
            {
                if (table[i] > max) max = table[i];
            }
            float inv = 1.0f / max;
            for (int i = 0; i < TableSize; i++)
                table[i] *= inv;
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
