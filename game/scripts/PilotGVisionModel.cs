using System;

namespace IronSkies.Game;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model for WWII unpressurized pilot
/// G-force visual physiology: peripheral grey-out, organic radial blackout tunnel vision,
/// and negative-G capillary redout.
/// <para>
/// Strictly invariant across normal steady flight (<c>[-1.5 G, +3.6 G]</c>), non-finite
/// inputs, and non-cockpit cameras (<c>Active == false</c>, all strengths exact
/// <c>0.0f</c>) so normal flight, takeoffs, approaches, and exterior views incur zero
/// overlay draw calls and zero GPU cost.
/// </para>
/// </summary>
public struct PilotGVisionModel
{
    /// <summary>Highest steady positive normal load factor guaranteed strictly invariant.</summary>
    public const double InvariantMaxPositiveG = 3.6;

    /// <summary>Lowest steady negative normal load factor guaranteed strictly invariant.</summary>
    public const double InvariantMinNegativeG = -1.5;

    /// <summary>Positive-G onset threshold above which retinal perfusion deficit accumulates.</summary>
    public const double PositiveGOnset = 3.8;

    /// <summary>Sustained positive-G level corresponding to complete retinal blackout.</summary>
    public const double PositiveGFull = 8.8;

    /// <summary>Negative-G onset threshold below which cranial capillary blood-rush accumulates.</summary>
    public const double NegativeGOnset = -1.6;

    /// <summary>Sustained negative-G level corresponding to full redout saturation.</summary>
    public const double NegativeGFull = -4.2;

    /// <summary>Minimum finite G clamp for numerical safety.</summary>
    public const double MinSafeG = -12.0;

    /// <summary>Maximum finite G clamp for numerical safety.</summary>
    public const double MaxSafeG = 16.0;

    /// <summary>Maximum integration timestep accepted per call (seconds).</summary>
    public const double MaxStepSeconds = 0.1;

    /// <summary>Visual strength threshold below which output snaps cleanly to inactive zero.</summary>
    public const float ActiveEpsilon = 0.0005f;

    /// <summary>Internal perfusion deficit snap-to-zero threshold when unloading.</summary>
    private const double StateZeroSnap = 0.0002;

    /// <summary>Wrap period (radians) for the physiological cardiac pulse phase.</summary>
    public const float PulsePhasePeriod = 628.31853f; // 100 * 2*pi

    private double _positiveDeficit;
    private double _negativeCongestion;
    private double _pulsePhase;

    /// <summary>
    /// Evaluated per-frame pilot visual physiology sample. Value type with zero allocations.
    /// </summary>
    public readonly record struct PilotGVisionSample(
        float GreyOut,
        float Blackout,
        float TunnelStrength,
        float RedOut,
        float PulsePhase,
        bool Active);

    /// <summary>Current normalized positive-G retinal perfusion deficit in <c>[0, 1]</c>.</summary>
    public readonly double PositiveDeficit => _positiveDeficit;

    /// <summary>Current normalized negative-G capillary congestion in <c>[0, 1]</c>.</summary>
    public readonly double NegativeCongestion => _negativeCongestion;

    /// <summary>Immediately clears all physiological integrators and pulse phase to exact zero.</summary>
    public void Reset()
    {
        _positiveDeficit = 0.0;
        _negativeCongestion = 0.0;
        _pulsePhase = 0.0;
    }

    /// <summary>
    /// Advances pilot visual physiology by <paramref name="deltaSeconds"/> for the given
    /// aircraft normal load factor <paramref name="normalG"/> (<c>Nz</c>, +1.0 G in level flight).
    /// </summary>
    public PilotGVisionSample Step(double normalG, double deltaSeconds, bool inCockpit)
    {
        if (!inCockpit)
        {
            Reset();
            return default;
        }

        double safeG = double.IsFinite(normalG)
            ? Math.Clamp(normalG, MinSafeG, MaxSafeG)
            : 1.0;

        double dt = double.IsFinite(deltaSeconds) && deltaSeconds > 0.0
            ? Math.Min(deltaSeconds, MaxStepSeconds)
            : 0.0;

        // Fast-path invariance: at rest within normal flight envelope (or with non-finite G
        // sanitized to 1.0 G), return exact zero with no state mutation.
        if (_positiveDeficit == 0.0
            && _negativeCongestion == 0.0
            && safeG <= PositiveGOnset
            && safeG >= NegativeGOnset)
        {
            _pulsePhase = 0.0;
            return default;
        }

        if (dt > 0.0)
        {
            StepPositiveDeficit(safeG, dt);
            StepNegativeCongestion(safeG, dt);
        }

        float pos = (float)_positiveDeficit;
        float neg = (float)_negativeCongestion;

        // Progressive positive-G visual cascade:
        //   +4.5..5.5 G -> peripheral grey-out (luminance desaturation + soft outer dimming)
        //   +6.0..7.5 G -> deepening organic radial blackout tunnel around central sight
        //   +8.5+ G     -> extreme sustained full blackout
        float greyOut = pos > 0.0f
            ? SmoothStep(0.0f, 0.52f, pos)
            : 0.0f;

        float tunnelStrength = pos > 0.10f
            ? SmoothStep(0.10f, 0.88f, pos)
            : 0.0f;

        float blackout = pos > 0.34f
            ? SmoothStep(0.34f, 0.98f, pos)
            : 0.0f;

        // Negative-G blood-rush capillary redout haze (-1.6 G onset, -2.5..-4.0 G veil).
        float redOut = neg > 0.0f
            ? Math.Clamp(neg, 0.0f, 1.0f)
            : 0.0f;

        bool active = greyOut > ActiveEpsilon
            || blackout > ActiveEpsilon
            || tunnelStrength > ActiveEpsilon
            || redOut > ActiveEpsilon;

        if (!active)
        {
            _pulsePhase = 0.0;
            return default;
        }

        if (dt > 0.0)
        {
            // Elevated heart rate under G stress (~1.3..2.1 Hz physiological throb).
            double stress = Math.Max(_positiveDeficit, _negativeCongestion);
            double omega = 2.6 + 2.2 * stress;
            _pulsePhase += dt * omega;
            if (_pulsePhase >= PulsePhasePeriod)
            {
                _pulsePhase %= PulsePhasePeriod;
            }
        }

        return new PilotGVisionSample(
            GreyOut: greyOut,
            Blackout: blackout,
            TunnelStrength: tunnelStrength,
            RedOut: redOut,
            PulsePhase: (float)_pulsePhase,
            Active: true);
    }

    private void StepPositiveDeficit(double safeG, double dt)
    {
        double target = ComputePositiveTarget(safeG);
        if (target > _positiveDeficit)
        {
            double u = Math.Clamp((safeG - PositiveGOnset) / (PositiveGFull - PositiveGOnset), 0.0, 1.0);
            double rate = 0.55 + 0.95 * u;
            double alpha = FirstOrderBlend(rate * dt);
            _positiveDeficit += (target - _positiveDeficit) * alpha;
        }
        else if (_positiveDeficit > target)
        {
            // Arterial perfusion restores faster when unloaded toward 1 G or negative G.
            double unloadFactor = Math.Clamp((PositiveGOnset - safeG) / 2.8, 0.0, 1.4);
            double rate = 0.60 + 0.65 * unloadFactor;
            double alpha = FirstOrderBlend(rate * dt);
            _positiveDeficit += (target - _positiveDeficit) * alpha;

            if (target == 0.0)
            {
                _positiveDeficit = Math.Max(0.0, _positiveDeficit - 0.012 * dt);
                if (_positiveDeficit <= StateZeroSnap)
                {
                    _positiveDeficit = 0.0;
                }
            }
        }

        _positiveDeficit = Math.Clamp(_positiveDeficit, 0.0, 1.0);
    }

    private void StepNegativeCongestion(double safeG, double dt)
    {
        double target = ComputeNegativeTarget(safeG);
        if (target > _negativeCongestion)
        {
            double v = Math.Clamp((NegativeGOnset - safeG) / (NegativeGOnset - NegativeGFull), 0.0, 1.0);
            double rate = 0.85 + 1.15 * v;
            double alpha = FirstOrderBlend(rate * dt);
            _negativeCongestion += (target - _negativeCongestion) * alpha;
        }
        else if (_negativeCongestion > target)
        {
            // Venous drainage accelerates promptly once back near +1 G or positive G.
            double drainFactor = Math.Clamp((safeG - NegativeGOnset) / 2.6, 0.0, 1.5);
            double rate = 0.70 + 0.65 * drainFactor;
            double alpha = FirstOrderBlend(rate * dt);
            _negativeCongestion += (target - _negativeCongestion) * alpha;

            if (target == 0.0)
            {
                _negativeCongestion = Math.Max(0.0, _negativeCongestion - 0.015 * dt);
                if (_negativeCongestion <= StateZeroSnap)
                {
                    _negativeCongestion = 0.0;
                }
            }
        }

        _negativeCongestion = Math.Clamp(_negativeCongestion, 0.0, 1.0);
    }

    private static double ComputePositiveTarget(double safeG)
    {
        if (safeG <= PositiveGOnset)
        {
            return 0.0;
        }

        double u = Math.Clamp((safeG - PositiveGOnset) / (PositiveGFull - PositiveGOnset), 0.0, 1.0);
        // Smooth concave hydrostatic equilibrium curve:
        //   +4.5 G -> ~0.18 (light grey-out)
        //   +5.0 G -> ~0.30 (clear peripheral grey-out, 0 blackout)
        //   +6.0 G -> ~0.53 (tunnel onset)
        //   +7.2 G -> ~0.76 (pronounced radial blackout tunnel)
        //   +8.5 G -> ~0.96, +8.8+ G -> 1.00 (full blackout)
        return Math.Clamp(u * (1.35 - 0.35 * u), 0.0, 1.0);
    }

    private static double ComputeNegativeTarget(double safeG)
    {
        if (safeG >= NegativeGOnset)
        {
            return 0.0;
        }

        double v = Math.Clamp((NegativeGOnset - safeG) / (NegativeGOnset - NegativeGFull), 0.0, 1.0);
        // Smooth capillary engorgement curve:
        //   -2.5 G -> ~0.40 (peripheral crimson haze)
        //   -3.0 G -> ~0.60 (pronounced translucent crimson-amber redout veil)
        //   -4.0 G -> ~0.94, -4.2- G -> 1.00 (saturated redout)
        return Math.Clamp(v * (1.25 - 0.25 * v), 0.0, 1.0);
    }

    /// <summary>
    /// Deterministic, platform-independent rational approximation of <c>1 - exp(-x)</c>
    /// for <c>x >= 0</c>, strictly bounded in <c>[0, 1)</c> with zero transcendental calls.
    /// </summary>
    private static double FirstOrderBlend(double x)
    {
        if (x <= 0.0)
        {
            return 0.0;
        }

        return 1.0 - 1.0 / (1.0 + x + 0.5 * x * x);
    }

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0f : 0.0f;
        }

        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
}
