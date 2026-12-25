using System;

namespace IronSkies.Game;

internal sealed partial class SpitfireSoundscapeSynth
{
    // Junkers Ju 87 Jericho-Trompete twin-spat wind-driven dive siren DSP state
    // (strictly silent and zero-cost unless HasDiveSiren / DiveSirenEnabled is active).
    private double _diveSirenGain;
    private double _diveSirenStep1;
    private double _diveSirenStep2;
    private double _diveSirenPhase1;
    private double _diveSirenPhase2;
    private double _diveSirenFlutterPhase;
    private double _diveSirenHarmonicMix;

    private void UpdateDiveSiren(in SpitfireAudioFrameState s, double smooth)
    {
        bool enabled = _profile.HasDiveSiren || s.DiveSirenEnabled;
        if (!enabled && _diveSirenGain <= 0.0)
        {
            return;
        }

        var siren = SpitfireAudioMath.ComputeDiveSiren(
            s.SpeedMs,
            s.DensityKgM3,
            s.DiveBrakeFraction,
            s.OnGround,
            enabled);
        double atten = s.CockpitView ? (0.34 + 0.46 * _canopyOpen) : _extAttenuation;
        double targetGain = siren.Gain * 0.20 * atten;
        _diveSirenGain += (targetGain - _diveSirenGain) * smooth;
        if (!enabled && _diveSirenGain < 1e-6)
        {
            _diveSirenGain = 0.0;
            return;
        }

        double hz1 = Math.Clamp(siren.FundamentalHz * _dopplerRatio, 260.0, 3200.0);
        // Twin undercarriage-spat sirens beat slightly against each other (~1.7% detune).
        double hz2 = Math.Clamp(hz1 * 1.017, 265.0, 3260.0);
        _diveSirenStep1 = hz1 * InvRate;
        _diveSirenStep2 = hz2 * InvRate;
        _diveSirenHarmonicMix = siren.HarmonicMix;
    }

    private void RenderDiveSiren(ref double airL, ref double airR)
    {
        _diveSirenPhase1 = Wrap(_diveSirenPhase1 + _diveSirenStep1);
        _diveSirenPhase2 = Wrap(_diveSirenPhase2 + _diveSirenStep2);
        _diveSirenFlutterPhase = Wrap(_diveSirenFlutterPhase + 18.0 * InvRate);

        double h = _diveSirenHarmonicMix;
        double s1 = Sin(_diveSirenPhase1)
            + h * (0.48 * Sin(2.0 * _diveSirenPhase1) + 0.22 * Sin(3.0 * _diveSirenPhase1));
        double s2 = Sin(_diveSirenPhase2)
            + h * (0.45 * Sin(2.0 * _diveSirenPhase2) + 0.20 * Sin(3.0 * _diveSirenPhase2));
        double flutter = 0.90 + 0.10 * Sin(_diveSirenFlutterPhase);
        double wailL = (0.58 * s1 + 0.42 * s2) * flutter * _diveSirenGain;
        double wailR = (0.42 * s1 + 0.58 * s2) * flutter * _diveSirenGain;
        airL += wailL;
        airR += wailR;
    }

    private static float[] BuildSineTable()
    {
        var table = new float[SineTableSize + 1];
        for (int i = 0; i < SineTableSize; i++)
            table[i] = (float)Math.Sin(Math.Tau * i / SineTableSize);
        table[SineTableSize] = 0.0f;
        return table;
    }
}
