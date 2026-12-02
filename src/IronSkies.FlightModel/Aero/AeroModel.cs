using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aero;

/// <summary>
/// Coefficient build-up. When an <see cref="AeroTable"/> is supplied it is authoritative
/// for the attached-flow regime; outside its alpha range the flat-plate post-stall model
/// takes over. Without a table, the linear coefficients in the definition are used.
/// </summary>
public static class AeroModel
{
    /// <summary>
    /// Maximum lift-coefficient increment from ground effect at the ground (h/b = 0) with
    /// strength 1. An engineering value: a wing in ground effect gains a few percent of
    /// lift at a given alpha; 0.1 ΔC_L is a conservative, bounded figure. Scaled by the
    /// per-aircraft <see cref="AircraftDefinition.GroundEffectStrength"/> and faded to
    /// zero at h/b = 1 (spec 0012 remaining work 2).
    /// </summary>
    private const double GroundEffectLiftSlope = 0.1;

    /// <summary>Lift coefficient from the table (or linear model) plus control/flap deltas.</summary>
    /// <param name="heightOverSpan">
    /// Wing height above the terrain divided by the wing span (h/b). The default
    /// (<see cref="double.PositiveInfinity"/>) is free air, so the ground-effect lift
    /// increment is zero and the result is unchanged. Only active when the definition sets
    /// <see cref="AircraftDefinition.GroundEffectStrength"/> &gt; 0.
    /// </param>
    public static double LiftCoefficient(
        AircraftDefinition d, double alpha, double elevator, double flaps,
        double heightOverSpan = double.PositiveInfinity)
    {
        double controlDelta = d.ClElevatorPerRad * elevator + d.ClFlapsPerUnit * flaps;

        double cl;
        if (d.Table is { } table && alpha >= table.MinAlphaRad && alpha <= table.MaxAlphaRad)
        {
            cl = table.ClAt(alpha) + controlDelta;
        }
        else
        {
            double attached = d.Cl0 + d.ClAlphaPerRad * alpha + controlDelta;
            double absAlpha = DeterministicMath.Abs(alpha);
            if (absAlpha <= d.AlphaStallRad)
            {
                cl = attached;
            }
            else
            {
                double t = DeterministicMath.Clamp(
                    (absAlpha - d.AlphaStallRad) / d.StallBlendRad, 0.0, 1.0);
                double flatPlate = 2.0 * DeterministicMath.Sin(alpha) * DeterministicMath.Cos(alpha);
                cl = DeterministicMath.Lerp(attached, flatPlate, t);
            }
        }

        double increment = GroundEffectLiftIncrement(d, heightOverSpan);
        return increment == 0.0 ? cl : cl + increment;
    }

    /// <summary>Drag coefficient: table (or parasite + induced) plus configuration deltas.</summary>
    /// <param name="heightOverSpan">
    /// Wing height above the terrain divided by the wing span (h/b). The default
    /// (<see cref="double.PositiveInfinity"/>) is free air, so the induced-drag reduction
    /// is zero and the result is unchanged. Only active when the definition sets
    /// <see cref="AircraftDefinition.GroundEffectStrength"/> &gt; 0.
    /// </param>
    public static double DragCoefficient(
        AircraftDefinition d, double alpha, double elevator, double flaps, double gear, double radiator,
        double heightOverSpan = double.PositiveInfinity)
    {
        double configuration = d.CdGear * gear + d.CdRadiator * radiator;
        double tableFlap = d.CdFlapsPerUnit * flaps;

        // Ground effect reduces only the induced part of the drag. The factor is 1 (no
        // reduction) unless the definition opts in, so the default path is byte-identical.
        double inducedFactor = InducedDragFactor(d, heightOverSpan);

        if (d.Table is { } table && alpha >= table.MinAlphaRad && alpha <= table.MaxAlphaRad)
        {
            // The table folds the induced drag into the total C_D, so the free-air induced
            // part is reconstructed from C_L and removed/reduced by the ground factor. This
            // is the least invasive split: it works whether C_D comes from a table or the
            // linear model, and is a no-op (returns 0) when the factor is 1.
            double cd = table.CdAt(alpha) + configuration + tableFlap;
            return cd - InducedDragReduction(d, alpha, elevator, flaps, inducedFactor);
        }

        // The induced drag is based on the base lift coefficient (without the ground-effect
        // lift increment): the increment is the lift-slope increase at a given alpha, while
        // the induced drag is set by the lift the wing must carry and is reduced by φ.
        // Basing it on the base C_L keeps the ground effect from ever increasing drag (the
        // textbook behaviour) and is a no-op (inducedFactor 1) when the effect is off.
        double baseLift = LiftCoefficient(d, alpha, elevator, flaps);
        double parasite = d.Cd0 + d.CdFlapsPerUnit * flaps + configuration;
        double induced = baseLift * baseLift
            / (DeterministicMath.Pi * d.OswaldEfficiency * d.AspectRatio);
        double attached = parasite + induced * inducedFactor;

        double absAlpha = DeterministicMath.Abs(alpha);
        if (absAlpha <= d.AlphaStallRad)
        {
            return attached;
        }

        double t = DeterministicMath.Clamp(
            (absAlpha - d.AlphaStallRad) / d.StallBlendRad, 0.0, 1.0);
        double sinAlpha = DeterministicMath.Sin(alpha);
        double flatPlate = parasite + 2.0 * sinAlpha * sinAlpha;
        return DeterministicMath.Lerp(attached, flatPlate, t);
    }

    /// <summary>Pitch-moment coefficient from the table (or linear model) plus elevator.</summary>
    public static double PitchMomentCoefficient(
        AircraftDefinition d, double alpha, double elevator, double pitchRateHat)
    {
        double cm = d.Table is { } table
            ? table.CmAt(DeterministicMath.Clamp(alpha, table.MinAlphaRad, table.MaxAlphaRad))
            : d.Cm0 + d.CmAlphaPerRad * alpha;

        return cm + d.CmElevatorPerRad * elevator + d.CmQ * pitchRateHat;
    }

    /// <summary>Side-force coefficient; positive β produces a force to the left.</summary>
    public static double SideCoefficient(AircraftDefinition d, double beta) =>
        -d.CyBetaPerRad * beta;

    /// <summary>
    /// McCormick's induced-drag factor φ = (16 h/b)² / (1 + (16 h/b)²): 1 in free air,
    /// 0 at the ground. Scaled by the per-aircraft strength between no effect (1) and the
    /// full textbook factor (φ), so the reduction never exceeds the textbook limit and the
    /// default (strength 0) returns exactly 1. See McCormick, <em>Aerodynamics, Aeronautics,
    /// and Flight Mechanics</em>, ch. 12 (ground effect).
    /// </summary>
    private static double InducedDragFactor(AircraftDefinition d, double heightOverSpan)
    {
        if (d.GroundEffectStrength <= 0.0 || double.IsInfinity(heightOverSpan))
        {
            return 1.0;
        }

        double x = 16.0 * heightOverSpan;
        double phi = x * x / (1.0 + x * x);
        return 1.0 - d.GroundEffectStrength * (1.0 - phi);
    }

    /// <summary>
    /// Free-air induced drag removed by the ground factor, <c>C_Di·(1 − φ)</c>. Zero when
    /// the factor is 1 (default), so the table-driven path is byte-identical when off.
    /// </summary>
    private static double InducedDragReduction(
        AircraftDefinition d, double alpha, double elevator, double flaps, double inducedFactor)
    {
        if (inducedFactor >= 1.0)
        {
            return 0.0;
        }

        // The free-air induced drag is reconstructed from the base C_L (without the
        // ground-effect lift increment) and reduced by the ground factor. Zero when the
        // factor is 1 (default), so the table-driven path is byte-identical when off.
        double cl = LiftCoefficient(d, alpha, elevator, flaps);
        double inducedFree = cl * cl
            / (DeterministicMath.Pi * d.OswaldEfficiency * d.AspectRatio);
        return inducedFree * (1.0 - inducedFactor);
    }

    /// <summary>
    /// Lift-coefficient increment from ground effect: <c>strength · GroundEffectLiftSlope ·
    /// smoothstep(1 − h/b)</c>, fading to zero at h/b = 1 with a continuous slope (no step
    /// as the wing leaves ground effect). Zero when off (default) or in free air.
    /// </summary>
    private static double GroundEffectLiftIncrement(AircraftDefinition d, double heightOverSpan)
    {
        if (d.GroundEffectStrength <= 0.0 || double.IsInfinity(heightOverSpan))
        {
            return 0.0;
        }

        double t = DeterministicMath.Clamp(1.0 - heightOverSpan, 0.0, 1.0);
        double smooth = t * t * (3.0 - 2.0 * t);
        return d.GroundEffectStrength * GroundEffectLiftSlope * smooth;
    }
}