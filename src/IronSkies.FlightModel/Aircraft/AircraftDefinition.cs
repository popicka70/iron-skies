using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Immutable description of an airframe and its aerodynamic coefficients.
/// All angles are radians; all quantities are SI. Values for
/// <see cref="TrainingAircraft"/> are plausible placeholders, **not** validated data.
/// </summary>
public sealed class AircraftDefinition
{
    public required string Id { get; init; }
    public required string DisplayName { get; init; }

    /// <summary>Historical aviation era (<see cref="AircraftEra.Ww2"/> default, <see cref="AircraftEra.Ww1"/> for 1914–1918; ADR-0072).</summary>
    public AircraftEra Era { get; init; } = AircraftEra.Ww2;

    /// <summary>True when the single synthesized engine is a WW1 air-cooled rotary (ADR-0072).</summary>
    public bool IsRotary { get; init; }

    // Mass and geometry
    public double EmptyMassKg { get; init; } = 3000.0;
    public double FuelMassKg { get; init; } = 400.0;
    public double FixedPayloadKg { get; init; }
    public FuelTank[]? FuelTanks { get; init; }

    /// <summary>
    /// Controls whether <see cref="FuelMassModel.At"/> runs on undamaged symmetric flight (default <c>true</c>).
    /// Newly-tanked Spec 0158 aircraft set <c>false</c> to preserve intact takeoff golden hashes bit-identically
    /// while still activating per-tank CoG shift on any leak, detachment, or manual asymmetric tank selection.
    /// </summary>
    public bool IntactFuelMassShift { get; init; } = true;

    /// <summary>Measured hit volumes from the optional <c>damage.json</c>; null keeps the generic layout.</summary>
    public DamageVolumeOverride[]? DamageVolumes { get; init; }

    /// <summary>Optional typed subsystem hit volumes (radiator, coolant header, oil cooler, oil tank) from <c>damage.json</c> (Spec 0158).</summary>
    public DamageSubSystemVolumeOverride[]? DamageSubSystemVolumes { get; init; }

    /// <summary>WW2 airframe structural archetype governing bending, torsion, and fatigue curves (Spec 0157).</summary>
    public StructuralArchetype StructuralArchetype { get; init; } = StructuralArchetype.SingleSparMetal;

    /// <summary>True on B-24J high-aspect-ratio Davis wing (<c>0.35 + 0.65 * I^1.15</c> residual bending override).</summary>
    public bool DavisWingOverride { get; init; }

    /// <summary>Optional per-axis cable redundancy [elevator, rudder, aileron] (default [1, 1, 1]; B-17G uses [2, 2, 1]).</summary>
    public int[]? CableRedundancy { get; init; }

    /// <summary>Primary control linkage construction (cable, pushrod, mixed; Spec 0157).</summary>
    public ControlLinkageKind ControlLinkageType { get; init; } = ControlLinkageKind.Cable;

    public double WingAreaM2 { get; init; } = 22.5;
    public double WingSpanM { get; init; } = 11.2;
    public double MeanChordM { get; init; } = 2.0;

    /// <summary>Overall length for airframe crash sweeps; 0 = derive from MeanChordM.</summary>
    public double FuselageLengthM { get; init; }

    // Lift
    public double Cl0 { get; init; } = 0.15;
    public double ClAlphaPerRad { get; init; } = 5.0;
    public double ClElevatorPerRad { get; init; } = 0.35;
    public double ClFlapsPerUnit { get; init; } = 0.55;
    public double AlphaStallRad { get; init; } = 0.28;
    public double StallBlendRad { get; init; } = 0.06;

    /// <summary>
    /// Propwash lift factor: the slipstream adds dynamic pressure over the wing,
    /// <c>Δq̄ = factor · thrust / wingArea</c> (Pa). 0 (default) disables it. A high
    /// power setting then lifts and rotates the aircraft differently (spec 0012 step 5).
    /// </summary>
    public double PropwashLiftFactor { get; init; }

    /// <summary>
    /// Ground-effect strength, 0 (default) … 1. When the wing is within about one span
    /// of the terrain the induced drag falls (McCormick's factor) and the <em>lift-curve
    /// slope</em> rises: the ground-effect C_L is the wing's own (attached) C_L scaled by
    /// the φ-reduced induced-angle ratio, faded to zero at <c>h/b ≈ 1</c> (spec 0012
    /// remaining work 2). Because the factor multiplies the wing's own C_L, the increment
    /// is zero at the zero-lift alpha and sign-correct at negative alpha. 0 leaves the
    /// pre-spec behaviour byte-identical; 1 is the full textbook effect. See
    /// <see cref="Aero.AeroModel"/> for the formulas.
    /// </summary>
    public double GroundEffectStrength { get; init; }

    /// <summary>Equipment against ice (spec 0087); none by default.</summary>
    public IceProtection IceProtection { get; init; }

    /// <summary>
    /// Propwash-on-tail factor, 0 (default) … 1. The slipstream raises the dynamic
    /// pressure used for the <em>elevator and rudder</em> control moments only, by
    /// <c>factor · Σ(T_i / discArea_i)</c> summed over the engines whose slipstream
    /// reaches the tail (spec 0012 remaining work 4). 0 leaves behaviour byte-identical.
    /// </summary>
    public double PropwashTailFactor { get; init; }

    /// <summary>
    /// Propeller diameter (m) for the synthesized single engine (no <c>engines</c> array).
    /// 0 (default) leaves the pre-S1 synthesized engine unchanged (no windmill/feather
    /// drag and no propwash-on-tail, which both need a disc area). Set it to the real
    /// propeller diameter so the single-engine propwash-on-tail and windmill drag apply
    /// (spec 0012 data pass).
    /// </summary>
    public double PropellerDiameterM { get; init; }

    /// <summary>
    /// Propeller + spinner moment of inertia (kg·m²) for the synthesized single engine.
    /// 0 (default) disables the gyroscopic precession moment. Set it (with a
    /// <see cref="Rotation"/>) to switch the propeller gyroscopics on for a single-engine
    /// aircraft (spec 0012 step 2 / data pass).
    /// </summary>
    public double PropellerInertiaKgM2 { get; init; }

    /// <summary>
    /// Propeller rotation for the synthesized single engine (seen from behind). None
    /// (default) keeps the pre-S1 path (no torque reaction, no gyroscopic precession);
    /// set it to the real hand to enable both (spec 0012 data pass).
    /// </summary>
    public EngineRotation Rotation { get; init; }

    /// <summary>
    /// Reduction gear ratio (propeller shaft RPM / engine RPM) for the synthesized single
    /// engine. Default 1.0 keeps legacy torque/gyro bit-identical (spec 0023 phase 1).
    /// </summary>
    public double PropellerGearRatio { get; init; } = 1.0;

    /// <summary>
    /// P-factor strength for the synthesized single engine. Default 0.0 (off, bit-identical).
    /// </summary>
    public double PFactorStrength { get; init; }

    /// <summary>
    /// Helical slipstream swirl factor for the synthesized single engine. Default 0.0 (off, bit-identical).
    /// </summary>
    public double SlipstreamSwirlFactor { get; init; }

    /// <summary>
    /// Aerodynamic propeller slipstream torque recovery fraction in [0, 0.85] for the
    /// synthesized single engine (and inherited default for multi-engine installations).
    /// Default 0.0 keeps legacy 100% raw shaft reaction torque bit-identical.
    /// </summary>
    public double SlipstreamTorqueRecovery { get; init; }

    /// <summary>
    /// Engine thrust-line side cant (degrees, positive = thrust canted right +Y). Default 0.0.
    /// </summary>
    public double EngineSideCantDeg { get; init; }

    /// <summary>
    /// Engine thrust-line down-thrust (degrees, positive = thrust angled down +Z). Default 0.0.
    /// </summary>
    public double EngineDownThrustDeg { get; init; }

    /// <summary>
    /// Fixed vertical stabilizer incidence offset (degrees, positive = nose-right +Cn / -Cy). Default 0.0.
    /// </summary>
    public double FinOffsetDeg { get; init; }

    /// <summary>
    /// Differential wing incidence / wash-in (degrees, positive = +Cl right-wing-down roll bias). Default 0.0.
    /// </summary>
    public double WingWashInDiffDeg { get; init; }

    /// <summary>
    /// Ground-set fixed aileron trim tab bias (normalised -0.5..+0.5, applied before q̄ scaling). Default 0.0.
    /// </summary>
    public double FixedAileronTabBias { get; init; }

    /// <summary>
    /// Ground-set fixed rudder trim tab bias (normalised -0.5..+0.5, applied before q̄ scaling). Default 0.0.
    /// </summary>
    public double FixedRudderTabBias { get; init; }

    /// <summary>
    /// Ground-set fixed elevator trim tab bias (normalised -0.5..+0.5, applied before q̄ scaling). Default 0.0.
    /// </summary>
    public double FixedElevatorTabBias { get; init; }

    /// <summary>
    /// Lock fourth-power wave-drag constant <c>K</c> in <c>ΔC_D = K · (M − M_cr)⁴</c>.
    /// Default 20 (Lock's fourth-power law, a typical transport/fighter value); only used
    /// when <see cref="CriticalMach"/> &gt; 0. The fourth-power law is an <em>onset</em>
    /// model: the drag-divergence Mach <c>M_dd</c> (where <c>dC_D/dM = 0.1</c>) follows as
    /// <c>M_dd = M_cr + (0.1 / (4·K))^(1/3) ≈ M_cr + 0.108</c>; the law is valid up to
    /// about <c>M_dd + 0.05–0.1</c>, beyond which a 2-D (alpha × Mach) table is needed.
    /// </summary>
    public double WaveDragFactor { get; init; } = 20.0;

    /// <summary>
    /// Critical Mach <c>M_cr</c>, 0 (default) = off. Above <c>M_cr</c> the lift-curve slope
    /// falls (lift-slope loss), a nose-down pitching-moment shift (Mach tuck) appears
    /// (<c>ΔC_m = −MachTuckFactor · (M − M_cr)</c>), and the wave drag rises by the
    /// Korn/Lock fourth-power law (<c>ΔC_D = WaveDragFactor · (M − M_cr)⁴</c>). Only used
    /// when the aircraft has no 2-D (alpha × Mach) <see cref="AeroTable"/>. See
    /// <see cref="Aero.AeroModel"/>.
    /// </summary>
    public double CriticalMach { get; init; }

    /// <summary>
    /// Structural never-exceed equivalent/indicated airspeed (V_NE / V_D, m/s IAS), 0 (default) = off.
    /// Above V_NE flutter onset, trim tuck/aileron reversal, and eventual structural failure apply
    /// (ADR-0020).
    /// </summary>
    public double VneIasMs { get; init; }

    /// <summary>
    /// Critical Mach structural limit M_crit_limit above which severe compressibility flutter and
    /// tail/wing structural overload apply, 0 (default) = off (ADR-0020).
    /// </summary>
    public double CriticalMachLimit { get; init; }

    /// <summary>
    /// Positive limit load factor (g), 0 (default) = off (ADR-0020). Ultimate failure occurs around 1.5x,
    /// reduced linearly by spar damage.
    /// </summary>
    public double LimitLoadPositiveG { get; init; }

    /// <summary>
    /// Negative limit load factor (g, <= 0), 0 (default) = off (ADR-0020).
    /// </summary>
    public double LimitLoadNegativeG { get; init; }

    /// <summary>
    /// Maximum flap extended speed (V_FE, m/s IAS), 0 (default) = off (ADR-0020).
    /// </summary>
    public double VfeFlapsMs { get; init; }

    /// <summary>
    /// Maximum landing gear extended speed (V_LE, m/s IAS), 0 (default) = off (ADR-0020).
    /// </summary>
    public double VleGearMs { get; init; }

    /// <summary>
    /// Mach-tuck factor: the nose-down <c>C_m</c> slope above <see cref="CriticalMach"/>
    /// (<c>ΔC_m = −MachTuckFactor · (M − M_cr)</c>). 0 (default) = no tuck; only used when
    /// <see cref="CriticalMach"/> &gt; 0.
    /// </summary>
    public double MachTuckFactor { get; init; }

    /// <summary>
    /// Buffet strength, 0 (default) = off. Above the stall (<c>|α| &gt; α_stall</c>) — or
    /// starting <see cref="BuffetOnsetMarginDeg"/> below <c>α_stall</c> when opted in — a small
    /// deterministic pitching/rolling moment oscillation is added, bounded by this value
    /// (spec 0012 step 6 goal 3 / spec 0023 phase 4). The oscillation is a deterministic
    /// function of the simulation time (a sum of incommensurate sinusoids), so it is
    /// reproducible and allocation-free.
    /// </summary>
    public double BuffetStrength { get; init; }

    /// <summary>
    /// Pre-stall buffet onset margin below <see cref="AlphaStallRad"/> (degrees, default 0.0 =
    /// legacy behavior starting only above <c>α_stall</c>). When &gt; 0, <c>BuffetIntensity</c>
    /// ramps smoothly from 0 at <c>α_stall − margin</c> to warn the pilot prior to stall break.
    /// </summary>
    public double BuffetOnsetMarginDeg { get; init; }

    /// <summary>
    /// Wing-drop strength, 0 (default) = off. Above the stall an asymmetric rolling moment
    /// grows with the stall blend, bounded by this value (spec 0012 step 6 goal 3 / spec 0023
    /// phase 4). It vanishes below the stall.
    /// </summary>
    public double WingDropStrength { get; init; }

    /// <summary>
    /// Deterministic wing-drop roll asymmetry bias in [−1, +1] (default 0.0 = legacy
    /// symmetric signum). Combined with <see cref="WingDropBetaScaleDeg"/> via
    /// <c>clamp(tanh(β / scale) + bias, −1, 1)</c> so even at β = 0 stall break drops
    /// consistently (positive = left-wing drop).
    /// </summary>
    public double WingDropBias { get; init; }

    /// <summary>
    /// Sideslip saturation scale (degrees) for smooth wing drop (default 0.0 = legacy
    /// discontinuous <c>sgn(β)</c>). When &gt; 0, replaces <c>sgn(β)</c> with smooth
    /// <c>clamp(tanh(β / scale) + WingDropBias, −1, 1)</c>.
    /// </summary>
    public double WingDropBetaScaleDeg { get; init; }

    /// <summary>
    /// Post-stall outer-wing aileron washout in [0, 1] (default 0.0 = off). Scales
    /// <see cref="ClAileronPerRad"/> by <c>1 − washout · stallBlend</c> above stall.
    /// </summary>
    public double StallAileronWashout { get; init; }

    /// <summary>
    /// Post-stall tailplane blanketing elevator washout in [0, 1] (default 0.0 = off).
    /// Scales elevator effectiveness by <c>1 − washout · stallBlend</c> above stall.
    /// </summary>
    public double StallElevatorWashout { get; init; }

    /// <summary>
    /// Post-stall pro-spin yaw-roll coupling (<c>∂C_n / ∂p̂</c> scaled by <c>stallBlend</c>,
    /// default 0.0 = off). Positive values produce yaw in the direction of the dropping wing
    /// during deep stall so incipient spins develop and recover via opposite rudder + stick forward.
    /// </summary>
    public double CnAlphaSpin { get; init; }

    // Drag
    public double Cd0 { get; init; } = 0.021;
    public double OswaldEfficiency { get; init; } = 0.80;
    public double CdGear { get; init; } = 0.020;
    public double CdFlapsPerUnit { get; init; } = 0.030;
    public double CdRadiator { get; init; } = 0.004;

    // Side force
    public double CyBetaPerRad { get; init; } = 0.30;

    /// <summary>Side force due to yaw rate (∂C_Y / ∂r̂, vertical tail damping). Default 0 (off).</summary>
    public double CyR { get; init; }

    /// <summary>Side force due to roll rate (∂C_Y / ∂p̂). Default 0 (off).</summary>
    public double CyP { get; init; }

    /// <summary>
    /// Rudder side force magnitude (∂C_Y / ∂δ_r, positive magnitude: positive nose-right rudder
    /// pushes the tail left, producing a −Y side force, matching <see cref="CyBetaPerRad"/>). Default 0 (off).
    /// </summary>
    public double CyRudderPerRad { get; init; }

    // Moments
    public double Cm0 { get; init; } = 0.02;
    public double CmAlphaPerRad { get; init; } = -0.60;
    public double CmElevatorPerRad { get; init; } = 1.20;
    public double CmQ { get; init; } = -12.0;

    /// <summary>Longitudinal downwash-lag pitch damping (∂C_m / ∂α̂̇, non-positive). Default 0 (off).</summary>
    public double CmAlphaDot { get; init; }

    /// <summary>Pitching-moment coefficient delta per unit flap deflection (0..1). Default 0.0 (off, bit-identical).</summary>
    public double CmFlapsPerUnit { get; init; }

    /// <summary>Pitching-moment coefficient delta when landing gear is extended (0..1). Default 0.0 (off, bit-identical).</summary>
    public double CmGear { get; init; }

    public double ClBetaPerRad { get; init; } = -0.08;
    public double ClAileronPerRad { get; init; } = 0.12;
    public double ClP { get; init; } = -0.40;

    /// <summary>Base rolling moment due to yaw rate (∂C_l / ∂r̂ at C_L = 0). Default 0 (off).</summary>
    public double ClR { get; init; }

    /// <summary>Lift-dependent rolling moment due to yaw rate: C_l_r = ClR + ClRPerCl * C_L. Default 0 (off).</summary>
    public double ClRPerCl { get; init; }

    /// <summary>Rolling moment from rudder (roll due to rudder), per rad. Default 0.</summary>
    public double ClRudderPerRad { get; init; } = 0.0;

    public double CnBetaPerRad { get; init; } = 0.10;
    public double CnRudderPerRad { get; init; } = 0.08;
    public double CnR { get; init; } = -0.15;

    /// <summary>Base yawing moment due to roll rate (∂C_n / ∂p̂ at C_L = 0). Default 0 (off).</summary>
    public double CnP { get; init; }

    /// <summary>Lift-dependent yawing moment due to roll rate: C_n_p = CnP + CnPPerCl * C_L. Default 0 (off).</summary>
    public double CnPPerCl { get; init; }

    public const double DefaultCmaWingBody = 0.38;
    public const double DefaultCnbFuselage = -0.055;

    /// <summary>
    /// Optional wing-body pitch stability derivative <c>C_mα,wb</c> (rad⁻¹) without horizontal tail
    /// (Spec 0156). Null defaults to <c>+0.38</c>; tailless aircraft set <see cref="CmAlphaPerRad"/>.
    /// </summary>
    public double? CmaWingBody { get; init; }

    /// <summary>
    /// Optional fuselage directional stability derivative <c>C_nβ,fus</c> (rad⁻¹) without vertical fin
    /// (Spec 0156). Null defaults to <c>-0.055</c>; finless flying wings set <see cref="CnBetaPerRad"/>.
    /// </summary>
    public double? CnbFuselage { get; init; }

    /// <summary>
    /// Optional vertical fin count override (Spec 0156): <c>0</c> = auto-detect from <c>damage.json</c>
    /// (fallback 1); <c>1</c> = single fin; <c>2</c> = twin fin.
    /// </summary>
    public int FinCount { get; init; }

    public double EffectiveCmaWingBody => CmaWingBody ?? DefaultCmaWingBody;
    public double EffectiveCnbFuselage => CnbFuselage ?? DefaultCnbFuselage;

    /// <summary>Yawing moment from aileron (adverse yaw), per rad. Default 0.</summary>
    public double CnAileronPerRad { get; init; } = 0.0;

    /// <summary>
    /// Reference dynamic pressure (Pa) for aileron control-force / aeroelastic stiffening:
    /// effectiveness scales by <c>1 / (1 + (q̄ / q_ref)²)</c>. Default 0 (off, bit-identical).
    /// </summary>
    public double AileronStiffeningQPa { get; init; }

    /// <summary>
    /// Reference dynamic pressure (Pa) for elevator control-force stiffening.
    /// Default 0 (off, bit-identical).
    /// </summary>
    public double ElevatorStiffeningQPa { get; init; }

    /// <summary>
    /// Reference dynamic pressure (Pa) for rudder control-force stiffening.
    /// Default 0 (off, bit-identical).
    /// </summary>
    public double RudderStiffeningQPa { get; init; }

    /// <summary>
    /// Optional transonic control-effectiveness roll-off slope above <see cref="CriticalMach"/>:
    /// <c>clamp(1 − slope · (M − M_cr), 0.25, 1.0)</c>. Default 0 (off, bit-identical).
    /// </summary>
    public double MachControlRolloff { get; init; }

    // Inertia (diagonal, body axes)
    public double IxxKgM2 { get; init; } = 1200.0;
    public double IyyKgM2 { get; init; } = 2200.0;
    public double IzzKgM2 { get; init; } = 3200.0;

    // Propulsion
    public double MaxStaticThrustN { get; init; } = 8000.0;
    public double FuelBurnKgPerSecondAtFullThrottle { get; init; } = 0.05;
    public double PropellerEfficiency { get; init; } = 0.85;

    /// <summary>
    /// Optional propeller efficiency schedule <c>η(J)</c> for the synthesized single engine
    /// (no <c>engines</c> array). When present it replaces the constant
    /// <see cref="PropellerEfficiency"/> (smooth blend into the static cap at low speed);
    /// absent (null) the constant is used, byte-identical. Per-engine
    /// <c>engines[].propellerEfficiencySchedule</c> overrides it.
    /// </summary>
    public PropellerEfficiencySchedule? PropellerEfficiencySchedule { get; init; }

    // Engine behaviour
    public double IdleRpm { get; init; } = 700.0;
    public double MaxRpm { get; init; } = 3000.0;
    public double RpmLagSeconds { get; init; } = 1.0;
    public double MaxManifoldPressureInHg { get; init; } = 67.0;
    public double BoostLimitSeconds { get; init; } = 300.0;
    public double CoolantMaxC { get; init; } = 135.0;
    public double OilMaxC { get; init; } = 95.0;

    /// <summary>Explicit aircraft-level cooling/propulsion class inherited by engines (Spec 0158).</summary>
    public CoolingType? CoolingType { get; init; }

    /// <summary>Explicit aircraft-level propeller governor class inherited by engines (Spec 0158).</summary>
    public PropGovernorType? PropGovernorType { get; init; }

    /// <summary>Pressurized glycol cap relief pressure in kPa for liquid-cooled engines (Spec 0158).</summary>
    public double CoolantCapPressureKpa { get; init; }

    /// <summary>Cylinder count per engine inherited by piston engines (Spec 0158).</summary>
    public int? CylinderCount { get; init; }

    /// <summary>Primary fuel chemistry inherited by engines and fuel-leak physics (Spec 0158).</summary>
    public FuelType? FuelType { get; init; }

    /// <summary>Historical chemical engine-bay extinguisher type (Spec 0159; defaults to <see cref="ExtinguisherType.None"/>).</summary>
    public ExtinguisherType ExtinguisherType { get; init; } = ExtinguisherType.None;

    /// <summary>Finite chemical extinguisher bottles installed per engine (Spec 0159; default 0).</summary>
    public int ExtinguisherCharges { get; init; }

    /// <summary>True on late Soviet aircraft equipped with exhaust-gas tank ullage inerting (-85% ullage blast risk; Spec 0159).</summary>
    public bool HasUllageInerting { get; init; }

    /// <summary>Ammunition propellant chemistry governing cook-off threshold (Spec 0159; default nitrocellulose 185 °C).</summary>
    public AmmoPropellantType AmmoPropellantType { get; init; } = AmmoPropellantType.Nitrocellulose;

    /// <summary>True on Lavochkin delta-drevesina wood-monocoque airframes (1.5× slower pyrolysis; Spec 0159).</summary>
    public bool DeltaDrevesina { get; init; }

    /// <summary>
    /// Engine indices positioned in the nose ahead of the windscreen that spray oil onto the canopy on oil leaks
    /// (empty array explicitly marks mid-engine / wing-mounted / jet / rocket types; Spec 0158).
    /// </summary>
    public int[]? TractorNoseEngineIndices { get; init; }

    public double TakeoffPowerW { get; init; }
    public double TakeoffRpm { get; init; }
    public double TakeoffManifoldPressureInHg { get; init; }
    public double TakeoffAltitudeLimitM { get; init; }
    public double TakeoffTimeLimitS { get; init; }
    public bool MixtureLeaningEnabled { get; init; }
    public bool AutoMixtureControl { get; init; }
    public double BestPowerMixture { get; init; } = 0.85;
    public double BestEconomyMixture { get; init; } = 0.65;
    public double RichCutoutRatio { get; init; } = 2.4;
    public double LeanCutoutRatio { get; init; } = 0.45;
    public TakeoffProfile Takeoff { get; init; } = new();

    /// <summary>Structural hit points used by the damage model.</summary>
    public double StructuralHealth { get; init; } = 1000.0;

    // Gun installations. Empty means unarmed.
    public WeaponDefinition[] Weapons { get; init; } = Array.Empty<WeaponDefinition>();

    /// <summary>Optional default wing-gun harmonization distance (m); 0 = parallel bore-sight (legacy).</summary>
    public double ConvergenceDistanceM { get; init; }

    /// <summary>Optional per-aircraft cockpit canopy visibility limits (degrees) for AI perception (spec 0036).</summary>
    public CanopyVisibility? Perception { get; init; }

    // Landing gear (taildragger by default). Override per aircraft.
    public GearLeg[] GearLegs { get; init; } = DefaultGear();

    /// <summary>True when at least one landing-gear leg is retractable.</summary>
    public bool HasRetractableGear
    {
        get
        {
            for (int i = 0; i < GearLegs.Length; i++)
            {
                if (GearLegs[i].Retractable)
                {
                    return true;
                }
            }

            return false;
        }
    }

    // Trim authority as a fraction of full control deflection.
    public TrimFit Trim { get; init; } = TrimFit.ElevatorOnly;
    public double TrimElevatorAuthority { get; init; } = 0.30;
    public double TrimAileronAuthority { get; init; } = 0.10;
    public double TrimRudderAuthority { get; init; } = 0.20;

    // Actuator travel times (0 = instant).
    public double FlapTravelSeconds { get; init; } = 8.0;
    public double GearTravelSeconds { get; init; } = 12.0;

    // Optional table-driven data. When present these override the linear coefficients
    // above (but control-surface and flap deltas still apply).
    public AeroTable? Table { get; init; }
    public EnginePowerTable? EnginePower { get; init; }

    /// <summary>
    /// Optional ordered list of supercharger gears for the synthesized single engine (no
    /// <c>engines</c> array). When present the full-throttle power comes from a
    /// <see cref="SuperchargerGearbox"/> (each gear's rated power + full-throttle height +
    /// density-ratio decay, automatic change at the crossover) instead of the single
    /// <see cref="EnginePower"/> curve. Absent (null/empty) the single curve is used,
    /// byte-identical. Per-engine <c>engines[].superchargerGears</c> overrides it.
    /// </summary>
    public SuperchargerGear[]? SuperchargerGears { get; init; }

    /// <summary>
    /// Optional per-engine installations. Empty means the legacy single-engine model:
    /// one engine at the origin, +X thrust, no torque reaction and no propeller drag,
    /// which keeps the pre-S1 simulation output byte-identical.
    /// </summary>
    public EngineDefinition[] Engines { get; init; } = Array.Empty<EngineDefinition>();

    private EngineDefinition[]? _engineUnits;

    /// <summary>The engines the simulator actually steps (one synthesized unit when absent).</summary>
    public EngineDefinition[] EngineUnits => _engineUnits ??= BuildEngineUnits();

    public int EngineCount => EngineUnits.Length;

    private EngineDefinition[] BuildEngineUnits()
    {
        if (Engines.Length > 0)
        {
            return Engines;
        }

        return new[]
        {
            new EngineDefinition
            {
                Id = "engine-1",
                IsRotary = IsRotary,
                PositionBody = Vec3.Zero,
                ThrustAxisBody = ApplyThrustCant(Vec3.UnitX, EngineSideCantDeg, EngineDownThrustDeg),
                Rotation = Rotation,
                PropellerDiameterM = PropellerDiameterM,
                PropellerInertiaKgM2 = PropellerInertiaKgM2,
                PropellerGearRatio = PropellerGearRatio,
                PFactorStrength = PFactorStrength,
                SlipstreamSwirlFactor = SlipstreamSwirlFactor,
                SlipstreamTorqueRecovery = SlipstreamTorqueRecovery,
                MaxStaticThrustN = MaxStaticThrustN,
                FuelBurnKgPerSecondAtFullThrottle = FuelBurnKgPerSecondAtFullThrottle,
                PropellerEfficiency = PropellerEfficiency,
                PropellerEfficiencySchedule = PropellerEfficiencySchedule,
                IdleRpm = IdleRpm,
                MaxRpm = MaxRpm,
                RpmLagSeconds = RpmLagSeconds,
                MaxManifoldPressureInHg = MaxManifoldPressureInHg,
                BoostLimitSeconds = BoostLimitSeconds,
                CoolantMaxC = CoolantMaxC,
                OilMaxC = OilMaxC,
                CoolingType = CoolingType ?? (CoolantMaxC >= 180.0 ? Aircraft.CoolingType.AirRadial : Aircraft.CoolingType.Liquid),
                PropGovernorType = PropGovernorType ?? Aircraft.PropGovernorType.CounterweightHydraulic,
                CoolantCapPressureKpa = CoolantCapPressureKpa,
                CylinderCount = CylinderCount ?? 12,
                FuelType = FuelType ?? Aircraft.FuelType.Avgas100,
                TractorNoseEngine = TractorNoseEngineIndices is not null
                    ? Array.IndexOf(TractorNoseEngineIndices, 0) >= 0
                    : true,
                EnginePower = EnginePower,
                SuperchargerGears = SuperchargerGears,
                TakeoffPowerW = TakeoffPowerW,
                TakeoffRpm = TakeoffRpm,
                TakeoffManifoldPressureInHg = TakeoffManifoldPressureInHg,
                TakeoffAltitudeLimitM = TakeoffAltitudeLimitM,
                TakeoffTimeLimitS = TakeoffTimeLimitS,
                MixtureLeaningEnabled = MixtureLeaningEnabled,
                AutoMixtureControl = AutoMixtureControl,
                BestPowerMixture = BestPowerMixture,
                BestEconomyMixture = BestEconomyMixture,
                RichCutoutRatio = RichCutoutRatio,
                LeanCutoutRatio = LeanCutoutRatio,
            },
        };
    }

    public double ZeroFuelMassKg => FixedPayloadKg == 0.0 ? EmptyMassKg : EmptyMassKg + FixedPayloadKg;
    public double MassKg => ZeroFuelMassKg + FuelMassKg;
    public double AspectRatio => WingSpanM * WingSpanM / WingAreaM2;

    public void Validate()
    {
        if (WingAreaM2 <= 0.0 || WingSpanM <= 0.0 || MeanChordM <= 0.0)
        {
            throw new InvalidOperationException($"{Id}: wing geometry must be positive.");
        }

        if (MassKg <= 0.0 || IxxKgM2 <= 0.0 || IyyKgM2 <= 0.0 || IzzKgM2 <= 0.0)
        {
            throw new InvalidOperationException($"{Id}: mass and inertia must be positive.");
        }

        if (!double.IsFinite(FixedPayloadKg) || FixedPayloadKg < 0.0)
            throw new InvalidOperationException($"{Id}: fixed payload must be finite and non-negative.");

        if (AlphaStallRad <= 0.0 || StallBlendRad <= 0.0)
        {
            throw new InvalidOperationException($"{Id}: stall angles must be positive.");
        }

        if (GearLegs.Length == 0)
        {
            throw new InvalidOperationException($"{Id}: at least one gear leg is required.");
        }

        for (int i = 0; i < GearLegs.Length; i++)
        {
            GearLegs[i].Validate(Id, i);
        }

        if (FlapTravelSeconds < 0.0 || GearTravelSeconds < 0.0)
        {
            throw new InvalidOperationException($"{Id}: travel times must not be negative.");
        }

        if (!IsValidTrimAuthority(TrimElevatorAuthority)
            || !IsValidTrimAuthority(TrimAileronAuthority)
            || !IsValidTrimAuthority(TrimRudderAuthority))
        {
            throw new InvalidOperationException($"{Id}: trim authorities must be finite and in 0..1.");
        }

        if (!IsValidRiggingAngleDeg(EngineSideCantDeg)
            || !IsValidRiggingAngleDeg(EngineDownThrustDeg)
            || !IsValidRiggingAngleDeg(FinOffsetDeg)
            || !IsValidRiggingAngleDeg(WingWashInDiffDeg))
        {
            throw new InvalidOperationException(
                $"{Id}: rigging angles must be finite and within ±15 deg.");
        }

        if (!IsValidFixedTabBias(FixedAileronTabBias)
            || !IsValidFixedTabBias(FixedRudderTabBias)
            || !IsValidFixedTabBias(FixedElevatorTabBias))
        {
            throw new InvalidOperationException(
                $"{Id}: fixed tab biases must be finite and within ±0.5.");
        }

        if (!double.IsFinite(PropellerGearRatio)
            || PropellerGearRatio <= 0.0 || PropellerGearRatio > 2.0)
        {
            throw new InvalidOperationException(
                $"{Id}: propellerGearRatio must be finite and in (0, 2].");
        }

        if (!double.IsFinite(PFactorStrength) || PFactorStrength < 0.0 || PFactorStrength > 5.0
            || !double.IsFinite(SlipstreamSwirlFactor)
            || SlipstreamSwirlFactor < 0.0 || SlipstreamSwirlFactor > 5.0)
        {
            throw new InvalidOperationException(
                $"{Id}: pFactorStrength and slipstreamSwirlFactor must be finite and in [0, 5].");
        }

        if (!double.IsFinite(SlipstreamTorqueRecovery)
            || SlipstreamTorqueRecovery < 0.0 || SlipstreamTorqueRecovery > 0.85)
        {
            throw new InvalidOperationException(
                $"{Id}: slipstreamTorqueRecovery must be finite and in [0, 0.85].");
        }

        if (!IsValidDerivativeBound(ClR, 2.0)
            || !IsValidDerivativeBound(ClRPerCl, 2.0)
            || !IsValidDerivativeBound(CnP, 2.0)
            || !IsValidDerivativeBound(CnPPerCl, 2.0)
            || !IsValidDerivativeBound(CyR, 5.0)
            || !IsValidDerivativeBound(CyP, 5.0))
        {
            throw new InvalidOperationException(
                $"{Id}: dynamic cross/side derivatives (clR, clRPerCl, cnP, cnPPerCl, cyR, cyP) must be finite and within bounds.");
        }

        if (!double.IsFinite(CyRudderPerRad) || CyRudderPerRad < 0.0 || CyRudderPerRad > 2.0)
        {
            throw new InvalidOperationException(
                $"{Id}: cyRudderPerRad must be finite and in [0, 2].");
        }

        if (!double.IsFinite(CmAlphaDot) || CmAlphaDot < -30.0 || CmAlphaDot > 0.0)
        {
            throw new InvalidOperationException(
                $"{Id}: cmAlphaDot must be finite and in [-30, 0].");
        }

        if (!double.IsFinite(CmFlapsPerUnit) || CmFlapsPerUnit < -2.0 || CmFlapsPerUnit > 2.0)
        {
            throw new InvalidOperationException(
                $"{Id}: cmFlapsPerUnit must be finite and in [-2, 2].");
        }

        if (!double.IsFinite(CmGear) || CmGear < -2.0 || CmGear > 2.0)
        {
            throw new InvalidOperationException(
                $"{Id}: cmGear must be finite and in [-2, 2].");
        }

        if (!IsValidStiffeningQPa(AileronStiffeningQPa)
            || !IsValidStiffeningQPa(ElevatorStiffeningQPa)
            || !IsValidStiffeningQPa(RudderStiffeningQPa))
        {
            throw new InvalidOperationException(
                $"{Id}: control stiffening q_ref values must be finite and in [0, 1e6] Pa.");
        }

        if (!double.IsFinite(MachControlRolloff) || MachControlRolloff < 0.0 || MachControlRolloff > 10.0)
        {
            throw new InvalidOperationException(
                $"{Id}: machControlRolloff must be finite and in [0, 10].");
        }

        if (!double.IsFinite(BuffetOnsetMarginDeg) || BuffetOnsetMarginDeg < 0.0
            || BuffetOnsetMarginDeg > 10.0
            || BuffetOnsetMarginDeg * DeterministicMath.DegToRad >= AlphaStallRad)
        {
            throw new InvalidOperationException(
                $"{Id}: buffetOnsetMarginDeg must be finite, in [0, 10], and less than alphaStallDeg.");
        }

        if (!double.IsFinite(WingDropBias) || WingDropBias < -1.0 || WingDropBias > 1.0)
        {
            throw new InvalidOperationException(
                $"{Id}: wingDropBias must be finite and in [-1, 1].");
        }

        if (!double.IsFinite(WingDropBetaScaleDeg) || WingDropBetaScaleDeg < 0.0 || WingDropBetaScaleDeg > 45.0)
        {
            throw new InvalidOperationException(
                $"{Id}: wingDropBetaScaleDeg must be finite and in [0, 45].");
        }

        if (!double.IsFinite(StallAileronWashout) || StallAileronWashout < 0.0 || StallAileronWashout > 1.0
            || !double.IsFinite(StallElevatorWashout) || StallElevatorWashout < 0.0 || StallElevatorWashout > 1.0)
        {
            throw new InvalidOperationException(
                $"{Id}: stallAileronWashout and stallElevatorWashout must be finite and in [0, 1].");
        }

        if (!double.IsFinite(CnAlphaSpin) || CnAlphaSpin < -2.0 || CnAlphaSpin > 2.0)
        {
            throw new InvalidOperationException(
                $"{Id}: cnAlphaSpin must be finite and in [-2, 2].");
        }

        if (CmaWingBody is { } cmaWb && (!double.IsFinite(cmaWb) || cmaWb < -3.0 || cmaWb > 2.0))
        {
            throw new InvalidOperationException(
                $"{Id}: cmaWingBody must be finite and in [-3, 2].");
        }

        if (CnbFuselage is { } cnbFus && (!double.IsFinite(cnbFus) || cnbFus < -1.0 || cnbFus > 1.0))
        {
            throw new InvalidOperationException(
                $"{Id}: cnbFuselage must be finite and in [-1, 1].");
        }

        if (FinCount < 0 || FinCount > 2)
        {
            throw new InvalidOperationException(
                $"{Id}: finCount must be 0 (auto), 1, or 2.");
        }

        if (ExtinguisherCharges < 0 || ExtinguisherCharges > 8)
        {
            throw new InvalidOperationException(
                $"{Id}: extinguisherCharges must be in [0, 8].");
        }

        if (CableRedundancy is { } cr
            && (cr.Length != 3 || cr[0] < 1 || cr[0] > 4 || cr[1] < 1 || cr[1] > 4 || cr[2] < 1 || cr[2] > 4))
        {
            throw new InvalidOperationException(
                $"{Id}: cableRedundancy must have 3 entries [elev, rud, ail] in [1, 4].");
        }

        if (!double.IsFinite(VneIasMs) || VneIasMs < 0.0 || VneIasMs > 600.0
            || !double.IsFinite(VfeFlapsMs) || VfeFlapsMs < 0.0 || VfeFlapsMs > 600.0
            || !double.IsFinite(VleGearMs) || VleGearMs < 0.0 || VleGearMs > 600.0
            || !double.IsFinite(CriticalMachLimit) || CriticalMachLimit < 0.0 || CriticalMachLimit > 2.0
            || !double.IsFinite(LimitLoadPositiveG) || LimitLoadPositiveG < 0.0 || LimitLoadPositiveG > 20.0
            || !double.IsFinite(LimitLoadNegativeG) || LimitLoadNegativeG < -15.0 || LimitLoadNegativeG > 0.0)
        {
            throw new InvalidOperationException(
                $"{Id}: structural envelope limits (VneIasMs/VfeFlapsMs/VleGearMs/CriticalMachLimit/LimitLoadPositiveG/LimitLoadNegativeG) out of range.");
        }

        for (int i = 0; i < Weapons.Length; i++)
        {
            Weapons[i].Validate(Id, i);
        }

        for (int i = 0; i < EngineUnits.Length; i++)
        {
            EngineUnits[i].Validate(Id, i);
        }
    }

    private static bool IsValidTrimAuthority(double value) =>
        double.IsFinite(value) && value >= 0.0 && value <= 1.0;

    private static bool IsValidRiggingAngleDeg(double value) =>
        double.IsFinite(value) && value >= -15.0 && value <= 15.0;

    private static bool IsValidFixedTabBias(double value) =>
        double.IsFinite(value) && value >= -0.5 && value <= 0.5;

    private static bool IsValidDerivativeBound(double value, double maxAbs) =>
        double.IsFinite(value) && value >= -maxAbs && value <= maxAbs;

    private static bool IsValidStiffeningQPa(double value) =>
        double.IsFinite(value) && value >= 0.0 && value <= 1_000_000.0;

    internal static Vec3 ApplyThrustCant(Vec3 baseAxis, double sideCantDeg, double downThrustDeg)
    {
        if (sideCantDeg == 0.0 && downThrustDeg == 0.0)
        {
            return baseAxis;
        }

        double sideRad = sideCantDeg * DeterministicMath.DegToRad;
        double downRad = downThrustDeg * DeterministicMath.DegToRad;
        double cosD = DeterministicMath.Cos(downRad);
        double sinD = DeterministicMath.Sin(downRad);
        double cosS = DeterministicMath.Cos(sideRad);
        double sinS = DeterministicMath.Sin(sideRad);

        // Pitch down (+Z) about +Y, then yaw right (+Y) about +Z.
        double x1 = baseAxis.X * cosD - baseAxis.Z * sinD;
        double y1 = baseAxis.Y;
        double z1 = baseAxis.X * sinD + baseAxis.Z * cosD;

        double x2 = x1 * cosS - y1 * sinS;
        double y2 = x1 * sinS + y1 * cosS;
        return new Vec3(x2, y2, z1).NormalizedOrZero();
    }

    /// <summary>
    /// Spitfire-like taildragger geometry. Main wheels just ahead of the CoG, tail wheel
    /// far aft and higher in body coordinates, so the aircraft settles nose-up.
    /// </summary>
    public static GearLeg[] DefaultGear() => new[]
    {
        new GearLeg
        {
            ContactBody = new Vec3(0.8, -0.85, 1.50),
            SpringNPerMeter = 70_000.0,
            DampingNsPerMeter = 22_000.0,
            MaxCompressionMeters = 0.40,
        },
        new GearLeg
        {
            ContactBody = new Vec3(0.8, 0.85, 1.50),
            SpringNPerMeter = 70_000.0,
            DampingNsPerMeter = 22_000.0,
            MaxCompressionMeters = 0.40,
        },
        new GearLeg
        {
            ContactBody = new Vec3(-4.9, 0.0, 0.41),
            SpringNPerMeter = 50_000.0,
            DampingNsPerMeter = 12_000.0,
            MaxCompressionMeters = 0.45,
            RollingFriction = 0.05,
            LateralFriction = 0.50,
            Braked = false,
            Steerable = true,
        },
    };

    /// <summary>Placeholder airframe used by the M0 demo; coefficients are not flight-test derived.</summary>
    public static AircraftDefinition TrainingAircraft => new()
    {
        Id = "training-01",
        DisplayName = "Training Aircraft (placeholder)",
    };
}

/// <summary>Control surfaces with cockpit-adjustable trim on this aircraft.</summary>
public readonly record struct TrimFit(
    bool Elevator = true,
    bool Aileron = false,
    bool Rudder = false)
{
    public static readonly TrimFit ElevatorOnly = new(true, false, false);
}

/// <summary>Data-driven take-off technique shared by scripts and engine-free tests.</summary>
public sealed record TakeoffProfile
{
    public double RotateSpeedMs { get; init; } = 45.0;
    public double? PitchTargetRad { get; init; }
    public double Flaps { get; init; }
    public double ThrottleRampSeconds { get; init; } = 4.0;
    public bool DirectRotation { get; init; }
}

/// <summary>Optional per-aircraft cockpit canopy visibility limits in degrees (spec 0036 step 2f).</summary>
public sealed record CanopyVisibility(
    double? RearBlindHalfAngleDeg = null,
    double? DownwardLimitForwardDeg = null,
    double? DownwardLimitSideDeg = null);

/// <summary>Pilot fuel-tank selector setting (Spec 0158).</summary>
public enum FuelSelectorMode : byte
{
    /// <summary>Automatic / all intact non-isolated tanks in drain-group order (default).</summary>
    All = 0,

    /// <summary>Center / fuselage main tank(s) only (zone 0).</summary>
    Main = 1,

    /// <summary>Port wing tank(s) only (zone 1).</summary>
    WingL = 2,

    /// <summary>Starboard wing tank(s) only (zone 2).</summary>
    WingR = 3,

    /// <summary>Crossfeed: draw evenly across all remaining non-empty internal tanks.</summary>
    Crossfeed = 4,
}

/// <summary>Normalised pilot inputs, −1…+1 (throttle 0…+1).</summary>
public readonly record struct Controls(
    double Elevator = 0.0,
    double Aileron = 0.0,
    double Rudder = 0.0,
    double Throttle = 0.0,
    double Flaps = 0.0,
    double GearDown = 1.0,
    double Radiator = 0.5,
    double Brake = 0.0,
    double TrimElevator = 0.0,
    double TrimAileron = 0.0,
    double TrimRudder = 0.0,
    double Mixture = 0.8,
    bool Fire = false,
    bool Extinguish = false,
    bool Release = false,
    bool Jettison = false,
    double BrakeLeft = 0.0,
    double BrakeRight = 0.0,
    bool TailwheelLock = false,
    bool FireRockets = false,
    WeaponFireMask FireMask = WeaponFireMask.All,
    FuelSelectorMode FuelSelector = FuelSelectorMode.All,
    byte FuelShutoffMask = 0,
    byte BoostPumpMask = 0x07,
    byte EngineExtinguishMask = 0,
    bool BlipSwitch = false)
{
    /// <summary>Default boost-pump mask with all 3 internal fuel-zone pumps enabled (bits 0..2).</summary>
    public const byte BoostPumpAllOn = 0x07;

    // Explicit values: `new()` on a struct runs the zeroing constructor and would
    // ignore the primary constructor's optional defaults (e.g. gear down).
    public static readonly Controls Neutral = new(GearDown: 1.0);

    public Controls Clamped() => new(
        DeterministicMath.Clamp(Elevator, -1.0, 1.0),
        DeterministicMath.Clamp(Aileron, -1.0, 1.0),
        DeterministicMath.Clamp(Rudder, -1.0, 1.0),
        DeterministicMath.Clamp(Throttle, 0.0, 1.0),
        DeterministicMath.Clamp(Flaps, 0.0, 1.0),
        DeterministicMath.Clamp(GearDown, 0.0, 1.0),
        DeterministicMath.Clamp(Radiator, 0.0, 1.0),
        DeterministicMath.Clamp(Brake, 0.0, 1.0),
        DeterministicMath.Clamp(TrimElevator, -1.0, 1.0),
        DeterministicMath.Clamp(TrimAileron, -1.0, 1.0),
        DeterministicMath.Clamp(TrimRudder, -1.0, 1.0),
        DeterministicMath.Clamp(Mixture, 0.0, 1.0),
        Fire,
        Extinguish,
        Release,
        Jettison,
        DeterministicMath.Clamp(BrakeLeft, 0.0, 1.0),
        DeterministicMath.Clamp(BrakeRight, 0.0, 1.0),
        TailwheelLock,
        FireRockets,
        FireMask,
        FuelSelector,
        FuelShutoffMask,
        BoostPumpMask,
        EngineExtinguishMask,
        BlipSwitch);
}
