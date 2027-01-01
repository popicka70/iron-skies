using System;
using IronSkies.FlightModel.Ai;

namespace IronSkies.Game;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model for unpressurized pilot
/// G-force and injury visual physiology: peripheral grey-out, organic radial blackout
/// tunnel vision, negative-G capillary redout, and wound peripheral vignette/fadeout.
/// <para>
/// Strictly invariant across normal steady flight (<c>[-1.5 G, +3.6 G]</c>) while healthy,
/// non-finite inputs, and non-cockpit cameras (<c>Active == false</c>, all strengths exact
/// <c>0.0f</c>) so normal flight, takeoffs, approaches, and exterior views incur zero
/// overlay draw calls and zero GPU cost.
/// </para>
/// <para>
/// The deficit/congestion integrators live in <see cref="PilotGPhysiology"/> (flight-model
/// core) so AI pilots black out under exactly the same rules (spec 0036). This type adds
/// only the visual cascade, wound vignette/fadeout, and the cardiac pulse.
/// </para>
/// </summary>
public struct PilotGVisionModel
{
    /// <summary>Highest steady positive normal load factor guaranteed strictly invariant.</summary>
    public const double InvariantMaxPositiveG = 3.6;

    /// <summary>Lowest steady negative normal load factor guaranteed strictly invariant.</summary>
    public const double InvariantMinNegativeG = -1.5;

    /// <summary>Positive-G onset threshold above which retinal perfusion deficit accumulates.</summary>
    public const double PositiveGOnset = PilotGPhysiology.PositiveGOnset;

    /// <summary>Sustained positive-G level corresponding to complete retinal blackout.</summary>
    public const double PositiveGFull = PilotGPhysiology.PositiveGFull;

    /// <summary>Negative-G onset threshold below which cranial capillary blood-rush accumulates.</summary>
    public const double NegativeGOnset = PilotGPhysiology.NegativeGOnset;

    /// <summary>Sustained negative-G level corresponding to full redout saturation.</summary>
    public const double NegativeGFull = PilotGPhysiology.NegativeGFull;

    /// <summary>Minimum finite G clamp for numerical safety.</summary>
    public const double MinSafeG = PilotGPhysiology.MinSafeG;

    /// <summary>Maximum finite G clamp for numerical safety.</summary>
    public const double MaxSafeG = PilotGPhysiology.MaxSafeG;

    /// <summary>Maximum integration timestep accepted per call (seconds).</summary>
    public const double MaxStepSeconds = PilotGPhysiology.MaxStepSeconds;

    /// <summary>Visual strength threshold below which output snaps cleanly to inactive zero.</summary>
    public const float ActiveEpsilon = 0.0005f;

    /// <summary>Wrap period (radians) for the physiological cardiac pulse phase.</summary>
    public const float PulsePhasePeriod = 628.31853f; // 100 * 2*pi

    private PilotGPhysiology _physiology;
    private double _pulsePhase;
    private double _woundFade;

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
    public readonly double PositiveDeficit => _physiology.PositiveDeficit;

    /// <summary>Current normalized negative-G capillary congestion in <c>[0, 1]</c>.</summary>
    public readonly double NegativeCongestion => _physiology.NegativeCongestion;

    /// <summary>Immediately clears all physiological integrators and pulse phase to exact zero.</summary>
    public void Reset()
    {
        _physiology.Reset();
        _pulsePhase = 0.0;
        _woundFade = 0.0;
    }

    /// <summary>
    /// Advances pilot visual physiology by <paramref name="deltaSeconds"/> for the given
    /// aircraft normal load factor <paramref name="normalG"/> (<c>Nz</c>, +1.0 G in level flight).
    /// </summary>
    public PilotGVisionSample Step(double normalG, double deltaSeconds, bool inCockpit, bool pilotWounded = false) =>
        Step(normalG, deltaSeconds, inCockpit, pilotWounded, pilotHealth01: 1.0, pilotPainShock: 0.0, pilotBleeding: false);

    /// <summary>
    /// Advances pilot visual physiology including graded wound peripheral crimson vignette,
    /// bleeding pulse, and smooth incapacitation fadeout in cockpit view. Strictly invariant
    /// (<c>Active == false</c>, zero GPU cost) when healthy and within normal steady flight G.
    /// </summary>
    public PilotGVisionSample Step(
        double normalG,
        double deltaSeconds,
        bool inCockpit,
        bool pilotWounded,
        double pilotHealth01,
        double pilotPainShock = 0.0,
        bool pilotBleeding = false)
    {
        if (!inCockpit)
        {
            Reset();
            return default;
        }

        double safeG = PilotGPhysiology.SanitizeG(normalG);
        double dt = PilotGPhysiology.SanitizeStep(deltaSeconds);
        double clampedHealth = double.IsFinite(pilotHealth01) ? Math.Clamp(pilotHealth01, 0.0, 1.0) : 1.0;
        double clampedShock = double.IsFinite(pilotPainShock) ? Math.Clamp(pilotPainShock, 0.0, 1.0) : 0.0;
        bool injured = clampedHealth < 0.999 || clampedShock > 0.001;
        bool incapacitated = clampedHealth <= 0.001;
        bool effectiveWounded = pilotWounded || injured;

        // Fast-path invariance: at rest within normal flight envelope and uninjured,
        // return exact zero with no state mutation and zero draw calls.
        double posOnset = effectiveWounded ? PilotGPhysiology.WoundedPositiveGOnset : PositiveGOnset;
        if (!injured
            && _woundFade <= 0.0
            && _physiology.AtRest
            && safeG <= posOnset
            && safeG >= NegativeGOnset)
        {
            _pulsePhase = 0.0;
            return default;
        }

        double fadeTarget = incapacitated ? 1.0 : 0.0;
        if (dt > 0.0 && _woundFade != fadeTarget)
        {
            double fadeAlpha = PilotGPhysiology.FirstOrderBlend((incapacitated ? 1.8 : 3.2) * dt);
            _woundFade += (fadeTarget - _woundFade) * fadeAlpha;
            if (Math.Abs(_woundFade - fadeTarget) < 0.0005)
            {
                _woundFade = fadeTarget;
            }
        }

        _physiology.Step(safeG, dt, effectiveWounded, clampedHealth);

        float pos = (float)_physiology.PositiveDeficit;
        float neg = (float)_physiology.NegativeCongestion;

        // Progressive positive-G visual cascade:
        //   +4.5..5.5 G -> peripheral grey-out (luminance desaturation + soft outer dimming)
        //   +6.0..7.5 G -> deepening organic radial blackout tunnel vision around central sight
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

        double woundStress = 0.0;
        if (injured || _woundFade > 0.0)
        {
            double severity = injured ? Math.Clamp(1.0 - clampedHealth, 0.0, 1.0) : 0.0;
            woundStress = Math.Clamp(severity + clampedShock * 0.5 + (pilotBleeding ? 0.15 : 0.0), 0.0, 1.0);

            float rawWoundRed = injured
                ? Math.Clamp((float)(0.10 + 0.40 * severity + 0.28 * clampedShock + (pilotBleeding ? 0.08 : 0.0)), 0.0f, 0.68f)
                : 0.0f;
            float fade = (float)_woundFade;
            float woundRed = rawWoundRed * (1.0f - 0.55f * fade) + 0.22f * fade;
            float woundGrey = injured
                ? Math.Clamp((float)(0.08 + 0.50 * severity + 0.18 * clampedShock), 0.0f, 0.85f)
                : 0.0f;
            float woundTunnel = (severity > 0.25 || clampedShock > 0.35 || fade > 0.0f)
                ? Math.Clamp((float)(Math.Max(0.0, severity - 0.20) * 0.72 + clampedShock * 0.25), 0.0f, 0.88f)
                : 0.0f;
            float woundBlackout = fade > 0.0005f
                ? Math.Clamp(fade * 0.94f, 0.0f, 0.94f)
                : (severity > 0.65 ? Math.Clamp((float)((severity - 0.65) * 0.65), 0.0f, 0.30f) : 0.0f);
            woundTunnel = MathF.Max(woundTunnel, fade * 0.95f);

            greyOut = MathF.Max(greyOut, woundGrey);
            tunnelStrength = MathF.Max(tunnelStrength, woundTunnel);
            blackout = MathF.Max(blackout, woundBlackout);
            redOut = MathF.Max(redOut, woundRed);
        }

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
            // Elevated heart rate under G stress or injury (~1.3..2.1 Hz physiological throb).
            double stress = Math.Max(Math.Max(_physiology.PositiveDeficit, _physiology.NegativeCongestion), woundStress);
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
