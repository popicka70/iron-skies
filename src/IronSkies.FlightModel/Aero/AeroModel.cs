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
    /// <summary>Lift coefficient from the table (or linear model) plus control/flap deltas.</summary>
    /// <param name="heightOverSpan">
    /// Wing height above the terrain divided by the wing span (h/b). The default
    /// (<see cref="double.PositiveInfinity"/>) is free air, so the ground-effect factor is
    /// exactly 1 and the result is unchanged. Only active when the definition sets
    /// <see cref="AircraftDefinition.GroundEffectStrength"/> &gt; 0.
    /// </param>
    /// <param name="mach">
    /// Free-stream Mach number. Only used when the definition supplies a 2-D (alpha × Mach)
    /// <see cref="AeroTable"/>; a 1-D table and the linear model ignore it, so the default
    /// (0) leaves the pre-spec path byte-identical.
    /// </param>
    public static double LiftCoefficient(
        AircraftDefinition d, double alpha, double elevator, double flaps,
        double heightOverSpan = double.PositiveInfinity, double mach = 0.0)
    {
        double controlDelta = d.ClElevatorPerRad * elevator + d.ClFlapsPerUnit * flaps;

        double cl;
        if (d.Table is { } table && alpha >= table.MinAlphaRad && alpha <= table.MaxAlphaRad)
        {
            cl = table.ClAt(alpha, mach) + controlDelta;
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

        // Compressibility lift-slope loss (spec 0012 step 6 goal 2): above the critical Mach
        // the lift-curve slope falls. The factor is exactly 1 (no change) when off (the
        // default CriticalMach 0), when a 2-D (alpha × Mach) table already carries the Mach
        // variation, or below the critical Mach, so the default path is byte-identical.
        cl *= LiftSlopeFactor(d, mach);

        // Ground effect raises the lift-curve slope: the factor multiplies the wing's own
        // (attached) C_L, so the increment is zero at the zero-lift alpha, has the same sign
        // as C_L at negative alpha, and vanishes in the stalled (flat-plate) region. The
        // factor is exactly 1 (no change) when off or in free air, so the default path is
        // byte-identical.
        double factor = GroundEffectLiftFactor(d, heightOverSpan);
        return factor == 1.0 ? cl : cl * factor;
    }

    /// <summary>Drag coefficient: table (or parasite + induced) plus configuration deltas.</summary>
    /// <param name="heightOverSpan">
    /// Wing height above the terrain divided by the wing span (h/b). The default
    /// (<see cref="double.PositiveInfinity"/>) is free air, so the induced-drag reduction
    /// is zero and the result is unchanged. Only active when the definition sets
    /// <see cref="AircraftDefinition.GroundEffectStrength"/> &gt; 0.
    /// </param>
    /// <param name="mach">
    /// Free-stream Mach number. Only used when the definition supplies a 2-D (alpha × Mach)
    /// <see cref="AeroTable"/>; a 1-D table and the linear model ignore it, so the default
    /// (0) leaves the pre-spec path byte-identical.
    /// </param>
    public static double DragCoefficient(
        AircraftDefinition d, double alpha, double elevator, double flaps, double gear, double radiator,
        double heightOverSpan = double.PositiveInfinity, double mach = 0.0)
    {
        double configuration = d.CdGear * gear + d.CdRadiator * radiator;
        double tableFlap = d.CdFlapsPerUnit * flaps;

        // Compressibility wave drag (spec 0012 step 6 goal 2): a Korn/Lock fourth-power rise
        // above the critical Mach. Exactly 0 (no change) when off (the default
        // CriticalMach 0), when a 2-D (alpha × Mach) table already carries the Mach
        // variation, or at/below M_cr, so the default path is byte-identical.
        double waveDrag = WaveDragIncrement(d, mach);

        // Ground effect reduces only the induced part of the drag. The factor is 1 (no
        // reduction) unless the definition opts in, so the default path is byte-identical.
        double inducedFactor = InducedDragFactor(d, heightOverSpan);

        if (d.Table is { } table && alpha >= table.MinAlphaRad && alpha <= table.MaxAlphaRad)
        {
            // The table folds clean-wing induced drag into total C_D(alpha). When flaps
            // deploy (flaps > 0), 1g flight trims to a lower alpha which drops table.CdAt(alpha);
            // add the missing flapped induced-drag increment plus partial-span Oswald efficiency
            // loss so flaps always generate real aerodynamic braking (Spec 0133). When flaps == 0
            // this term is skipped completely, keeping clean flight bit-identical.
            double cd = table.CdAt(alpha, mach) + configuration + tableFlap;
            if (flaps > 0.0 && d.ClFlapsPerUnit > 0.0)
            {
                double clClean = table.ClAt(alpha, mach) + d.ClElevatorPerRad * elevator;
                double clFlapped = clClean + d.ClFlapsPerUnit * flaps;
                double piAr = DeterministicMath.Pi * d.AspectRatio;
                double eClean = DeterministicMath.Max(0.25, d.OswaldEfficiency);
                double eFlap = EffectiveFlapOswald(eClean, flaps);
                double cdiClean = clClean * clClean / (piAr * eClean);
                double cdiFlapped = clFlapped * clFlapped / (piAr * eFlap);
                cd += DeterministicMath.Max(0.0, cdiFlapped - cdiClean);
            }

            return cd - InducedDragReduction(d, alpha, elevator, flaps, inducedFactor) + waveDrag;
        }

        // The induced drag is based on the base lift coefficient (without the ground-effect
        // lift increment): the increment is the lift-slope increase at a given alpha, while
        // the induced drag is set by the lift the wing must carry and is reduced by φ.
        // Basing it on the base C_L keeps the ground effect from ever increasing drag (the
        // textbook behaviour) and is a no-op (inducedFactor 1) when the effect is off.
        double baseLift = LiftCoefficient(d, alpha, elevator, flaps);
        double parasite = d.Cd0 + d.CdFlapsPerUnit * flaps + configuration;
        double effectiveOswald = flaps > 0.0 && d.ClFlapsPerUnit > 0.0
            ? EffectiveFlapOswald(DeterministicMath.Max(0.25, d.OswaldEfficiency), flaps)
            : d.OswaldEfficiency;
        double induced = baseLift * baseLift
            / (DeterministicMath.Pi * effectiveOswald * d.AspectRatio);
        double attached = parasite + induced * inducedFactor;

        double absAlpha = DeterministicMath.Abs(alpha);
        if (absAlpha <= d.AlphaStallRad)
        {
            return attached + waveDrag;
        }

        double t = DeterministicMath.Clamp(
            (absAlpha - d.AlphaStallRad) / d.StallBlendRad, 0.0, 1.0);
        double sinAlpha = DeterministicMath.Sin(alpha);
        double flatPlate = parasite + 2.0 * sinAlpha * sinAlpha;
        return DeterministicMath.Lerp(attached, flatPlate, t) + waveDrag;
    }

    /// <summary>Pitch-moment coefficient from the table (or linear model) plus elevator.</summary>
    /// <param name="mach">
    /// Free-stream Mach number. Only used when the definition supplies a 2-D (alpha × Mach)
    /// <see cref="AeroTable"/>; a 1-D table and the linear model ignore it, so the default
    /// (0) leaves the pre-spec path byte-identical.
    /// </param>
    public static double PitchMomentCoefficient(
        AircraftDefinition d, double alpha, double elevator, double pitchRateHat, double mach = 0.0) =>
        PitchMomentCoefficient(d, alpha, elevator, pitchRateHat, mach, 0.0, 0.0, 0.0);

    /// <summary>Pitch-moment coefficient from the table (or linear model) plus elevator and downwash lag.</summary>
    public static double PitchMomentCoefficient(
        AircraftDefinition d, double alpha, double elevator, double pitchRateHat, double mach,
        double alphaDotHat) =>
        PitchMomentCoefficient(d, alpha, elevator, pitchRateHat, mach, alphaDotHat, 0.0, 0.0);

    /// <summary>Pitch-moment coefficient from the table (or linear model) plus elevator, downwash lag, flaps and gear.</summary>
    public static double PitchMomentCoefficient(
        AircraftDefinition d, double alpha, double elevator, double pitchRateHat, double mach,
        double alphaDotHat, double flaps, double gear)
    {
        double cm = d.Table is { } table
            ? table.CmAt(DeterministicMath.Clamp(alpha, table.MinAlphaRad, table.MaxAlphaRad), mach)
            : d.Cm0 + d.CmAlphaPerRad * alpha;

        // Compressibility Mach tuck (spec 0012 step 6 goal 2): a nose-down C_m shift above
        // the critical Mach. Exactly 0 (no change) when off (the default CriticalMach 0),
        // when a 2-D (alpha × Mach) table already carries the Mach variation, or at/below
        // M_cr, so the default path is byte-identical.
        cm += TuckIncrement(d, mach);

        double result = cm + d.CmElevatorPerRad * elevator + d.CmQ * pitchRateHat;
        if (d.CmAlphaDot != 0.0)
        {
            result += d.CmAlphaDot * alphaDotHat;
        }
        if (d.CmFlapsPerUnit != 0.0 && flaps != 0.0)
        {
            result += d.CmFlapsPerUnit * flaps;
        }
        if (d.CmGear != 0.0 && gear != 0.0)
        {
            result += d.CmGear * gear;
        }

        return result;
    }

    /// <summary>Side-force coefficient; positive β produces a force to the left.</summary>
    public static double SideCoefficient(AircraftDefinition d, double beta) =>
        -d.CyBetaPerRad * beta;

    /// <summary>Side-force coefficient including rudder, yaw-rate and roll-rate terms.</summary>
    public static double SideCoefficient(
        AircraftDefinition d, double beta, double rudder, double yawRateHat, double rollRateHat)
    {
        double cy = -d.CyBetaPerRad * beta;
        if (d.CyRudderPerRad != 0.0)
        {
            cy -= d.CyRudderPerRad * rudder;
        }
        if (d.CyR != 0.0)
        {
            cy += d.CyR * yawRateHat;
        }
        if (d.CyP != 0.0)
        {
            cy += d.CyP * rollRateHat;
        }
        return cy;
    }

    /// <summary>
    /// Dynamic-pressure control stiffening factor:
    /// <c>1 / (1 + (q̄ / q_ref)²)</c>. Returns 1 when <paramref name="stiffeningQPa"/> ≤ 0
    /// (the default), keeping legacy aircraft bit-identical.
    /// </summary>
    public static double ControlStiffeningFactor(double dynamicPressurePa, double stiffeningQPa)
    {
        if (stiffeningQPa <= 0.0 || dynamicPressurePa <= 0.0)
        {
            return 1.0;
        }

        double ratio = dynamicPressurePa / stiffeningQPa;
        return 1.0 / (1.0 + ratio * ratio);
    }

    /// <summary>
    /// Transonic control-effectiveness factor above <see cref="AircraftDefinition.CriticalMach"/>:
    /// <c>clamp(1 − MachControlRolloff · (M − M_cr), 0.25, 1.0)</c>. Returns 1 when off
    /// (default <see cref="AircraftDefinition.MachControlRolloff"/> = 0) or at/below M_cr.
    /// </summary>
    public static double MachControlFactor(AircraftDefinition d, double mach)
    {
        if (d.MachControlRolloff <= 0.0 || d.CriticalMach <= 0.0 || mach <= d.CriticalMach)
        {
            return 1.0;
        }

        double excess = mach - d.CriticalMach;
        return DeterministicMath.Clamp(1.0 - d.MachControlRolloff * excess, 0.25, 1.0);
    }

    /// <summary>
    /// Post-stall blend in [0, 1], ramping from 0 at <see cref="AircraftDefinition.AlphaStallRad"/>
    /// to 1 at <c>AlphaStallRad + StallBlendRad</c>.
    /// </summary>
    public static double StallBlend(AircraftDefinition d, double alpha) =>
        DeterministicMath.Clamp(
            (DeterministicMath.Abs(alpha) - d.AlphaStallRad) / d.StallBlendRad, 0.0, 1.0);

    /// <summary>
    /// Buffet envelope blend in [0, 1]. Returns <see cref="StallBlend"/> unchanged when
    /// <see cref="AircraftDefinition.BuffetOnsetMarginDeg"/> is 0 (legacy default); when &gt; 0,
    /// ramps smoothly from 0 at <c>alpha_stall − margin</c> to 0.35 at <c>alpha_stall</c> and 1.0
    /// at full stall.
    /// </summary>
    public static double BuffetBlend(AircraftDefinition d, double alpha)
    {
        double stallBlend = StallBlend(d, alpha);
        if (d.BuffetOnsetMarginDeg <= 0.0)
        {
            return stallBlend;
        }

        double marginRad = d.BuffetOnsetMarginDeg * DeterministicMath.DegToRad;
        double onsetAlpha = d.AlphaStallRad - marginRad;
        double preStall = DeterministicMath.Clamp(
            (DeterministicMath.Abs(alpha) - onsetAlpha) / marginRad, 0.0, 1.0);
        return 0.35 * preStall + 0.65 * stallBlend;
    }

    /// <summary>
    /// Wing-drop directional factor in [−1, +1]. When <see cref="AircraftDefinition.WingDropBetaScaleDeg"/>
    /// is 0 and <see cref="AircraftDefinition.WingDropBias"/> is 0 (legacy default), preserves
    /// exact <c>sgn(β)</c>. When <see cref="AircraftDefinition.WingDropBetaScaleDeg"/> &gt; 0,
    /// returns smooth <c>clamp(tanh(β / scale) + WingDropBias, −1, 1)</c>.
    /// </summary>
    public static double WingDropFactor(AircraftDefinition d, double beta)
    {
        if (d.WingDropBetaScaleDeg > 0.0)
        {
            double scaleRad = d.WingDropBetaScaleDeg * DeterministicMath.DegToRad;
            return DeterministicMath.Clamp(
                DeterministicMath.Tanh(beta / scaleRad) + d.WingDropBias, -1.0, 1.0);
        }

        double dropSign = beta > 0.0 ? 1.0 : beta < 0.0 ? -1.0 : 1.0;
        return d.WingDropBias == 0.0
            ? dropSign
            : DeterministicMath.Clamp(dropSign + d.WingDropBias, -1.0, 1.0);
    }

    /// <summary>
    /// High-AoA control washout factor <c>1 − washout · stallBlend</c>. Returns 1.0 when
    /// <paramref name="washout"/> ≤ 0 or <paramref name="stallBlend"/> ≤ 0 (legacy bit-identical).
    /// </summary>
    public static double StallControlWashoutFactor(double washout, double stallBlend) =>
        washout > 0.0 && stallBlend > 0.0
            ? DeterministicMath.Max(0.0, 1.0 - washout * stallBlend)
            : 1.0;

    // ---- Compressibility (spec 0012 step 6 goal 2) -------------------------------
    // All three terms are gated on the per-aircraft critical/drAG-divergence Mach and are
    // skipped entirely when the definition supplies a 2-D (alpha × Mach) table (the table
    // already carries the Mach variation). Each returns the identity (1 or 0) when off, so
    // the default path is byte-identical.

    /// <summary>Fractional lift-curve-slope loss per unit Mach above the critical Mach.</summary>
    private const double LiftSlopeLossPerMach = 1.0;

    /// <summary>Floor on the lift-slope factor (the slope never falls below half).</summary>
    private const double MinLiftSlopeFactor = 0.5;

    /// <summary>
    /// Lift-slope factor from the compressibility loss above the critical Mach:
    /// <c>1 − LiftSlopeLossPerMach · (M − M_cr)</c>, floored at <see cref="MinLiftSlopeFactor"/>.
    /// Exactly 1 when off (default <see cref="AircraftDefinition.CriticalMach"/> 0), when a
    /// 2-D table is present, or at/below the critical Mach. See Anderson,
    /// <em>Fundamentals of Aerodynamics</em>, ch. 7 (the lift slope peaks near M_cr, then
    /// falls as the shock forms).
    /// </summary>
    private static double LiftSlopeFactor(AircraftDefinition d, double mach)
    {
        if (d.CriticalMach <= 0.0 || mach <= d.CriticalMach || d.Table is { HasMach: true })
        {
            return 1.0;
        }

        double loss = LiftSlopeLossPerMach * (mach - d.CriticalMach);
        return DeterministicMath.Clamp(1.0 - loss, MinLiftSlopeFactor, 1.0);
    }

    /// <summary>
    /// Wave-drag increment from the Korn/Lock fourth-power law
    /// <c>ΔC_D = WaveDragFactor · (M − M_cr)⁴</c> above the critical Mach
    /// <c>M_cr</c>. Exactly 0 when off (default <see cref="AircraftDefinition.CriticalMach"/> 0),
    /// when a 2-D table is present, or at/below <c>M_cr</c>. The fourth-power law is an
    /// <em>onset</em> model: the drag-divergence Mach <c>M_dd</c> (where <c>dC_D/dM = 0.1</c>)
    /// follows from it as <c>M_dd = M_cr + (0.1 / (4·K))^(1/3) ≈ M_cr + 0.108</c> for the
    /// default <c>K = 20</c>; the law is valid up to about <c>M_dd + 0.05–0.1</c>, beyond
    /// which a 2-D (alpha × Mach) table is needed for the steeper rise. See Lock's
    /// fourth-power law; Anderson, <em>Fundamentals of Aerodynamics</em>; Hoerner,
    /// <em>Fluid-Dynamic Drag</em>.
    /// </summary>
    private static double WaveDragIncrement(AircraftDefinition d, double mach)
    {
        if (d.CriticalMach <= 0.0 || mach <= d.CriticalMach
            || d.Table is { HasMach: true })
        {
            return 0.0;
        }

        double dm = mach - d.CriticalMach;
        double dm2 = dm * dm;
        return d.WaveDragFactor * dm2 * dm2;
    }

    /// <summary>
    /// Nose-down Mach-tuck pitching-moment increment <c>ΔC_m = −MachTuckFactor · (M − M_cr)</c>
    /// above the critical Mach. Exactly 0 when off (default <see cref="AircraftDefinition.MachTuckFactor"/> 0
    /// or <see cref="AircraftDefinition.CriticalMach"/> 0), when a 2-D table is present, or
    /// at/below <c>M_cr</c>. See Anderson, <em>Fundamentals of Aerodynamics</em> (Mach tuck);
    /// NACA ACR/WR reports on the P-38/P-47 dive compressibility (public domain).
    /// </summary>
    private static double TuckIncrement(AircraftDefinition d, double mach)
    {
        if (d.CriticalMach <= 0.0 || d.MachTuckFactor <= 0.0 || mach <= d.CriticalMach
            || d.Table is { HasMach: true })
        {
            return 0.0;
        }

        return -d.MachTuckFactor * (mach - d.CriticalMach);
    }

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

        double phi = McCormickPhi(heightOverSpan);
        return 1.0 - d.GroundEffectStrength * (1.0 - phi);
    }

    /// <summary>
    /// McCormick's induced-drag factor φ = (16 h/b)² / (1 + (16 h/b)²): 1 in free air,
    /// 0 at the ground. Smooth and monotonic in h/b. See McCormick, <em>Aerodynamics,
    /// Aeronautics, and Flight Mechanics</em>, ch. 12 (ground effect).
    /// </summary>
    private static double McCormickPhi(double heightOverSpan)
    {
        double x = 16.0 * heightOverSpan;
        return x * x / (1.0 + x * x);
    }

    /// <summary>
    /// Partial-span flap span-efficiency reduction (Roskam/Hoerner): deploying inboard flaps
    /// distorts the lift distribution away from elliptical, lowering Oswald efficiency by ~10%
    /// at full deflection (Spec 0133). Identical to <paramref name="oswaldClean"/> when flaps == 0.
    /// </summary>
    private static double EffectiveFlapOswald(double oswaldClean, double flaps)
    {
        double f = DeterministicMath.Clamp(flaps, 0.0, 1.0);
        return DeterministicMath.Max(0.25, oswaldClean * (1.0 - 0.10 * f));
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
        double oswald = flaps > 0.0 && d.ClFlapsPerUnit > 0.0
            ? EffectiveFlapOswald(DeterministicMath.Max(0.25, d.OswaldEfficiency), flaps)
            : d.OswaldEfficiency;
        double inducedFree = cl * cl
            / (DeterministicMath.Pi * oswald * d.AspectRatio);
        return inducedFree * (1.0 - inducedFactor);
    }

    /// <summary>
    /// Ground-effect lift factor <c>C_L,ge / C_L = 1 + strength · (a_ge / a_free − 1) ·
    /// smoothstep(1 − h/b)</c>. Ground effect raises the <em>lift-curve slope</em>, so the
    /// increment is proportional to the wing's own (attached) C_L — it is zero at the
    /// zero-lift alpha, has the same sign as C_L at negative alpha, and vanishes in the
    /// stalled (flat-plate) region. In ground effect the effective aspect ratio rises to
    /// <c>AR / φ</c> (McCormick's φ), so the 3-D lift slope <c>a = a0 / (1 + a0/(π e AR))</c>
    /// increases. With <c>K = a0/(π e AR) = a/(π e AR − a)</c> (a = the free-air 3-D slope,
    /// <see cref="AircraftDefinition.ClAlphaPerRad"/>), the slope ratio is
    /// <c>(1 + K)/(1 + φ K)</c>; for a typical fighter (AR ≈ 5.6, e ≈ 0.8) this is a
    /// <b>+10–11 % lift-slope gain at h/b ≈ 0.1</b>, matching the textbook figure. The
    /// per-aircraft strength scales the gain and a smoothstep (C1) fades it to zero at
    /// <c>h/b = 1</c>. Returns exactly 1 (no change) when off (strength 0) or in free air,
    /// so the default path is byte-identical. See McCormick, <em>Aerodynamics, Aeronautics,
    /// and Flight Mechanics</em>, ch. 12; Hoerner, <em>Fluid-Dynamic Lift</em>, ch. 14.
    /// </summary>
    private static double GroundEffectLiftFactor(AircraftDefinition d, double heightOverSpan)
    {
        if (d.GroundEffectStrength <= 0.0 || double.IsInfinity(heightOverSpan))
        {
            return 1.0;
        }

        // Smoothstep fade to zero at h/b = 1 (C1 continuous, no step as the wing leaves
        // ground effect). Zero at/above one span, so the factor is exactly 1 there.
        double t = DeterministicMath.Clamp(1.0 - heightOverSpan, 0.0, 1.0);
        double fade = t * t * (3.0 - 2.0 * t);
        if (fade <= 0.0)
        {
            return 1.0;
        }

        // Lift-slope gain from the φ-reduced induced angle (effective AR → AR/φ). K is the
        // ratio of the 2-D to the free-air 3-D lift slope; clamp it to ≥ 0 (a wing already
        // at the 2-D slope cannot gain more).
        double piEAr = DeterministicMath.Pi * d.OswaldEfficiency * d.AspectRatio;
        double a = d.ClAlphaPerRad;
        double denom = piEAr - a;
        double k = denom > 0.0 ? a / denom : 0.0;

        double phi = McCormickPhi(heightOverSpan);
        double slopeRatio = (1.0 + k) / (1.0 + phi * k);

        return 1.0 + d.GroundEffectStrength * (slopeRatio - 1.0) * fade;
    }
}