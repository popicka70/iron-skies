using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// WW2 unpressurised, no-G-suit pilot G physiology: positive-G retinal perfusion deficit
/// (grey-out → tunnel → blackout) and negative-G capillary congestion (redout), each a
/// first-order integrator toward a load-dependent equilibrium.
/// <para>
/// Single source of truth for <b>both</b> the player's vision overlay
/// (<c>game/scripts/PilotGVisionModel.cs</c>) and AI perception
/// (<see cref="PilotPerception"/>, spec 0036): AI pilots black out under exactly the same
/// rules as the player. Deterministic (no transcendental calls), zero allocation.
/// </para>
/// </summary>
public struct PilotGPhysiology
{
    /// <summary>Positive-G onset threshold above which retinal perfusion deficit accumulates.</summary>
    public const double PositiveGOnset = 3.8;

    /// <summary>Sustained positive-G level corresponding to complete retinal blackout.</summary>
    public const double PositiveGFull = 8.8;

    /// <summary>Reduced positive-G onset threshold when the pilot is <c>PilotCondition.Wounded</c> (Spec 0157).</summary>
    public const double WoundedPositiveGOnset = 2.8;

    /// <summary>Reduced sustained positive-G full blackout threshold when wounded (Spec 0157).</summary>
    public const double WoundedPositiveGFull = 6.8;

    /// <summary>Severely wounded / hypovolemic positive-G onset threshold (<c>pilotHealth &lt;= 0.45</c>).</summary>
    public const double SeverelyWoundedPositiveGOnset = 2.3;

    /// <summary>Severely wounded / hypovolemic full blackout threshold (<c>pilotHealth &lt;= 0.45</c>).</summary>
    public const double SeverelyWoundedPositiveGFull = 5.8;

    /// <summary>Arterial recovery rate multiplier when wounded (halved recovery, Spec 0157).</summary>
    public const double WoundedRecoveryRateScale = 0.5;

    /// <summary>Arterial recovery rate multiplier when severely wounded / bleeding heavily.</summary>
    public const double SeverelyWoundedRecoveryRateScale = 0.35;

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

    /// <summary>Internal snap-to-zero threshold when unloading.</summary>
    private const double StateZeroSnap = 0.0002;

    private double _positiveDeficit;
    private double _negativeCongestion;

    /// <summary>Normalised positive-G retinal perfusion deficit in <c>[0, 1]</c>.</summary>
    public readonly double PositiveDeficit => _positiveDeficit;

    /// <summary>Normalised negative-G capillary congestion in <c>[0, 1]</c>.</summary>
    public readonly double NegativeCongestion => _negativeCongestion;

    /// <summary>True when both integrators are exactly zero.</summary>
    public readonly bool AtRest => _positiveDeficit == 0.0 && _negativeCongestion == 0.0;

    /// <summary>Clears both integrators to exact zero.</summary>
    public void Reset()
    {
        _positiveDeficit = 0.0;
        _negativeCongestion = 0.0;
    }

    /// <summary>Clamps a load factor to the safe range; non-finite becomes +1 G.</summary>
    public static double SanitizeG(double normalG) => double.IsFinite(normalG)
        ? DeterministicMath.Clamp(normalG, MinSafeG, MaxSafeG)
        : 1.0;

    /// <summary>Clamps a timestep to <c>[0, MaxStepSeconds]</c>; invalid becomes 0.</summary>
    public static double SanitizeStep(double deltaSeconds) =>
        double.IsFinite(deltaSeconds) && deltaSeconds > 0.0
            ? DeterministicMath.Min(deltaSeconds, MaxStepSeconds)
            : 0.0;

    /// <summary>
    /// Advances both integrators. <paramref name="safeG"/> and <paramref name="dt"/> must
    /// already be sanitised (<see cref="SanitizeG"/>, <see cref="SanitizeStep"/>).
    /// </summary>
    public void Step(double safeG, double dt) => Step(safeG, dt, wounded: false);

    /// <summary>
    /// Advances both integrators with optional wounded-pilot physiology (Spec 0157):
    /// <c>wounded == false</c> is bit-identical to <see cref="Step(double, double)"/>;
    /// <c>wounded == true</c> lowers positive-G onset/full thresholds (3.8-&gt;2.8 g, 8.8-&gt;6.8 g)
    /// and halves arterial recovery rate.
    /// </summary>
    public void Step(double safeG, double dt, bool wounded) =>
        Step(safeG, dt, wounded, pilotHealth01: wounded ? 0.55 : 1.0);

    /// <summary>
    /// Advances both integrators with graded pilot-health G-tolerance: healthy (<c>!wounded</c>)
    /// is bit-identical to <see cref="Step(double, double)"/>; moderate wounds lower onset to 2.8 g
    /// and halve recovery; severe wounds (<paramref name="pilotHealth01"/> &lt;= 0.45) lower onset
    /// further toward 2.3 g and slow arterial recovery to 0.35x.
    /// </summary>
    public void Step(double safeG, double dt, bool wounded, double pilotHealth01)
    {
        if (dt <= 0.0)
        {
            return;
        }

        bool severe = wounded && double.IsFinite(pilotHealth01) && pilotHealth01 <= 0.45;
        StepPositiveDeficit(safeG, dt, wounded, severe);
        StepNegativeCongestion(safeG, dt, wounded, severe);
    }

    private void StepPositiveDeficit(double safeG, double dt, bool wounded, bool severe)
    {
        double onset = severe ? SeverelyWoundedPositiveGOnset : (wounded ? WoundedPositiveGOnset : PositiveGOnset);
        double full = severe ? SeverelyWoundedPositiveGFull : (wounded ? WoundedPositiveGFull : PositiveGFull);
        double recoveryScale = severe ? SeverelyWoundedRecoveryRateScale : (wounded ? WoundedRecoveryRateScale : 1.0);
        double target = PositiveTarget(safeG, wounded, severe ? 0.35 : (wounded ? 0.55 : 1.0));
        if (target > _positiveDeficit)
        {
            double u = DeterministicMath.Clamp(
                (safeG - onset) / (full - onset), 0.0, 1.0);
            double rate = 0.55 + 0.95 * u;
            double alpha = FirstOrderBlend(rate * dt);
            _positiveDeficit += (target - _positiveDeficit) * alpha;
        }
        else if (_positiveDeficit > target)
        {
            // Arterial perfusion restores faster when unloaded toward 1 G or negative G.
            double unloadFactor = DeterministicMath.Clamp((onset - safeG) / 2.8, 0.0, 1.4);
            double rate = (0.60 + 0.65 * unloadFactor) * recoveryScale;
            double alpha = FirstOrderBlend(rate * dt);
            _positiveDeficit += (target - _positiveDeficit) * alpha;

            if (target == 0.0)
            {
                double linearTail = 0.012 * recoveryScale;
                _positiveDeficit = DeterministicMath.Max(0.0, _positiveDeficit - linearTail * dt);
                if (_positiveDeficit <= StateZeroSnap)
                {
                    _positiveDeficit = 0.0;
                }
            }
        }

        _positiveDeficit = DeterministicMath.Clamp(_positiveDeficit, 0.0, 1.0);
    }

    private void StepNegativeCongestion(double safeG, double dt, bool wounded, bool severe)
    {
        double recoveryScale = severe ? SeverelyWoundedRecoveryRateScale : (wounded ? WoundedRecoveryRateScale : 1.0);
        double target = NegativeTarget(safeG);
        if (target > _negativeCongestion)
        {
            double v = DeterministicMath.Clamp(
                (NegativeGOnset - safeG) / (NegativeGOnset - NegativeGFull), 0.0, 1.0);
            double rate = 0.85 + 1.15 * v;
            double alpha = FirstOrderBlend(rate * dt);
            _negativeCongestion += (target - _negativeCongestion) * alpha;
        }
        else if (_negativeCongestion > target)
        {
            // Venous drainage accelerates promptly once back near +1 G or positive G.
            double drainFactor = DeterministicMath.Clamp((safeG - NegativeGOnset) / 2.6, 0.0, 1.5);
            double rate = (0.70 + 0.65 * drainFactor) * recoveryScale;
            double alpha = FirstOrderBlend(rate * dt);
            _negativeCongestion += (target - _negativeCongestion) * alpha;

            if (target == 0.0)
            {
                double linearTail = 0.015 * recoveryScale;
                _negativeCongestion = DeterministicMath.Max(0.0, _negativeCongestion - linearTail * dt);
                if (_negativeCongestion <= StateZeroSnap)
                {
                    _negativeCongestion = 0.0;
                }
            }
        }

        _negativeCongestion = DeterministicMath.Clamp(_negativeCongestion, 0.0, 1.0);
    }

    /// <summary>
    /// Equilibrium positive-G deficit: +4.5 G ≈ 0.18 (light grey-out), +5.0 G ≈ 0.30,
    /// +6.0 G ≈ 0.53 (tunnel onset), +7.2 G ≈ 0.76, +8.8 G and above → 1.0 (blackout).
    /// </summary>
    public static double PositiveTarget(double safeG) => PositiveTarget(safeG, wounded: false);

    /// <summary>Equilibrium positive-G deficit accounting for <paramref name="wounded"/> pilot state (Spec 0157).</summary>
    public static double PositiveTarget(double safeG, bool wounded) =>
        PositiveTarget(safeG, wounded, pilotHealth01: wounded ? 0.55 : 1.0);

    /// <summary>Equilibrium positive-G deficit accounting for graded <paramref name="pilotHealth01"/>.</summary>
    public static double PositiveTarget(double safeG, bool wounded, double pilotHealth01)
    {
        bool severe = wounded && double.IsFinite(pilotHealth01) && pilotHealth01 <= 0.45;
        double onset = severe ? SeverelyWoundedPositiveGOnset : (wounded ? WoundedPositiveGOnset : PositiveGOnset);
        double full = severe ? SeverelyWoundedPositiveGFull : (wounded ? WoundedPositiveGFull : PositiveGFull);
        if (safeG <= onset)
        {
            return 0.0;
        }

        double u = DeterministicMath.Clamp(
            (safeG - onset) / (full - onset), 0.0, 1.0);
        return DeterministicMath.Clamp(u * (1.35 - 0.35 * u), 0.0, 1.0);
    }

    /// <summary>
    /// Equilibrium negative-G congestion: −2.5 G ≈ 0.40, −3.0 G ≈ 0.60,
    /// −4.0 G ≈ 0.94, −4.2 G and below → 1.0 (saturated redout).
    /// </summary>
    public static double NegativeTarget(double safeG)
    {
        if (safeG >= NegativeGOnset)
        {
            return 0.0;
        }

        double v = DeterministicMath.Clamp(
            (NegativeGOnset - safeG) / (NegativeGOnset - NegativeGFull), 0.0, 1.0);
        return DeterministicMath.Clamp(v * (1.25 - 0.25 * v), 0.0, 1.0);
    }

    /// <summary>
    /// Deterministic rational approximation of <c>1 - exp(-x)</c> for <c>x &gt;= 0</c>,
    /// bounded in <c>[0, 1)</c> with zero transcendental calls.
    /// </summary>
    public static double FirstOrderBlend(double x)
    {
        if (x <= 0.0)
        {
            return 0.0;
        }

        return 1.0 - 1.0 / (1.0 + x + 0.5 * x * x);
    }

    /// <summary>Cubic smoothstep on doubles (0 below <paramref name="edge0"/>, 1 above
    /// <paramref name="edge1"/>).</summary>
    public static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0 : 0.0;
        }

        double t = DeterministicMath.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
