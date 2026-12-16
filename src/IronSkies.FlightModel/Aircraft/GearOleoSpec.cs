using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Swivel and steering behaviour for a tail or nose landing-gear wheel (ADR-0017 §1 / Spec 0027 Phase 3).
/// </summary>
public enum WheelMode
{
    /// <summary>Legacy rudder-linked steering (<c>±0.6 rad</c> when <see cref="GearLeg.Steerable"/>).</summary>
    Legacy = 0,

    /// <summary>Limited-angle rudder-linked steering (<see cref="GearLeg.MaxSteerDeg"/>, default <c>±6°</c>).</summary>
    Steered = 1,

    /// <summary>Free-swivelling caster wheel with low lateral resistance (<see cref="GearLeg.CasterSwivelFriction"/>).</summary>
    Castering = 2,

    /// <summary>Locked straight when tailwheel lock is engaged or stick is held aft; otherwise limited steer / free caster.</summary>
    Lockable = 3,
}

/// <summary>
/// Optional nonlinear pneumatic-hydraulic oleo shock absorber + series tyre law (ADR-0017 §1).
/// Computes load from polytropic gas compression <c>P0 * (r / (r - (r - 1) * strokeRatio))^gamma</c>
/// plus quadratic orifice velocity damping <c>c * v * |v|</c>, avoiding the 4–6 W linear dashpot spike.
/// </summary>
public sealed class GearOleoSpec
{
    /// <summary>Static gas-spring precharge load at zero stroke (N). Must be positive.</summary>
    public double StaticPressureLoadN { get; init; } = 3_500.0;

    /// <summary>Polytropic gas exponent <c>gamma</c> in <c>[1.0, 1.6]</c> (typical nitrogen oleo ≈ 1.3).</summary>
    public double GasSpringExponent { get; init; } = 1.3;

    /// <summary>Chamber volume compression ratio <c>V0 / V_min</c> across <c>MaxCompressionMeters</c> (&gt; 1.0).</summary>
    public double FullStrokeCompressionRatio { get; init; } = 3.2;

    /// <summary>Hydraulic orifice quadratic damping during compression (<c>N·s²/m²</c>).</summary>
    public double OrificeCompressionNs2PerM2 { get; init; } = 2_400.0;

    /// <summary>Check-valve orifice damping during rebound (<c>N·s²/m²</c>; 0 uses 2.5× compression orifice).</summary>
    public double OrificeReboundNs2PerM2 { get; init; }

    /// <summary>Series pneumatic tyre vertical stiffness (<c>N/m</c>; 0 applies deflection directly to the oleo).</summary>
    public double TyreStiffnessNPerM { get; init; }

    public void Validate(string aircraftId, int legIndex)
    {
        if (!double.IsFinite(StaticPressureLoadN) || StaticPressureLoadN <= 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {legIndex} oleo.staticPressureLoadN must be finite and positive.");
        }

        if (!double.IsFinite(GasSpringExponent) || GasSpringExponent < 1.0 || GasSpringExponent > 1.6)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {legIndex} oleo.gasSpringExponent must be in [1.0, 1.6].");
        }

        if (!double.IsFinite(FullStrokeCompressionRatio) || FullStrokeCompressionRatio <= 1.0 || FullStrokeCompressionRatio > 12.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {legIndex} oleo.fullStrokeCompressionRatio must be in (1.0, 12.0].");
        }

        if (!double.IsFinite(OrificeCompressionNs2PerM2) || OrificeCompressionNs2PerM2 < 0.0
            || !double.IsFinite(OrificeReboundNs2PerM2) || OrificeReboundNs2PerM2 < 0.0
            || !double.IsFinite(TyreStiffnessNPerM) || TyreStiffnessNPerM < 0.0)
        {
            throw new InvalidOperationException(
                $"{aircraftId}: gear leg {legIndex} oleo orifice/tyre parameters must be finite and non-negative.");
        }
    }

    /// <summary>
    /// Evaluates oleo + series-tyre normal reaction (N) deterministically with zero heap allocations.
    /// </summary>
    public double ComputeNormalLoadN(
        double penetrationMeters,
        double maxTravelMeters,
        double compressionRateMs,
        double reboundScale = 1.0)
    {
        if (penetrationMeters <= 0.0 || maxTravelMeters <= 0.0)
        {
            return 0.0;
        }

        double strokeM = penetrationMeters;
        double rateMs = compressionRateMs;
        if (TyreStiffnessNPerM > 0.0)
        {
            // Series compliance split: the pneumatic tyre takes load equal to gas + initial orifice,
            // bounded smoothly so soft first contact engages the tyre before telescoping the strut.
            double estRatio = DeterministicMath.Clamp(penetrationMeters / maxTravelMeters, 0.0, 0.96);
            double gasEst = GasLoadAtRatio(estRatio);
            double tyreDeflection = DeterministicMath.Clamp(gasEst / TyreStiffnessNPerM, 0.0, penetrationMeters * 0.45);
            strokeM = DeterministicMath.Max(0.0, penetrationMeters - tyreDeflection);
            rateMs *= strokeM / DeterministicMath.Max(1e-4, penetrationMeters);
        }

        double ratio = strokeM / maxTravelMeters;
        double clampedRatio = DeterministicMath.Min(ratio, 0.97);
        double gasLoad = GasLoadAtRatio(clampedRatio);

        // Smooth bottoming reserve past 95 % of nominal oleo travel.
        double overtravelM = DeterministicMath.Max(0.0, strokeM - 0.95 * maxTravelMeters);
        double stopLoad = overtravelM > 0.0
            ? StaticPressureLoadN * FullStrokeCompressionRatio * (overtravelM / DeterministicMath.Max(0.02, 0.25 * maxTravelMeters)) * 6.0
            : 0.0;

        double orificeCoef = rateMs >= 0.0
            ? OrificeCompressionNs2PerM2
            : (OrificeReboundNs2PerM2 > 0.0 ? OrificeReboundNs2PerM2 : OrificeCompressionNs2PerM2 * 2.5) * reboundScale;
        double engagement = DeterministicMath.Min(strokeM / (0.04 * maxTravelMeters), 1.0);
        double dampingLoad = engagement * orificeCoef * rateMs * DeterministicMath.Abs(rateMs);

        return DeterministicMath.Max(0.0, gasLoad + stopLoad + dampingLoad);
    }

    private double GasLoadAtRatio(double clampedStrokeRatio)
    {
        double denom = DeterministicMath.Max(
            0.05,
            FullStrokeCompressionRatio - (FullStrokeCompressionRatio - 1.0) * clampedStrokeRatio);
        double volRatio = FullStrokeCompressionRatio / denom;
        return StaticPressureLoadN * DeterministicMath.Pow(volRatio, GasSpringExponent);
    }
}
