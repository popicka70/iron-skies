namespace IronSkies.FlightModel.Combat;

/// <summary>
/// The kind of an external or internal store. <see cref="Bomb"/> and <see cref="Rocket"/> are
/// released and become free projectiles; <see cref="DropTank"/> stays attached, feeds
/// the engines first and can be jettisoned full or empty (spec 0011 S5); <see cref="Cargo"/>
/// and <see cref="Paratroop"/> are non-explosive transport loads (spec 0129).
/// </summary>
public enum StoreKind
{
    Bomb = 0,
    Rocket = 1,
    DropTank = 2,
    Cargo = 3,
    Paratroop = 4,
    Torpedo = 5,
}

/// <summary>
/// Physical warhead/casing class driving blast scaling, ejecta cone geometry,
/// delayed subterranean geysering, and incendiary ignition multiplier (spec 0057).
/// </summary>
public enum WarheadClass : byte
{
    GeneralPurpose = 0,
    MediumCapacity = 1,
    HighCapacity = 2,
    ArmorPiercing = 3,
    SemiArmorPiercing = 4,
    IncendiaryThermite = 5,
    IncendiaryOil = 6,
    RocketHe = 7,
    FuelTank = 8,
    Torpedo = 9,
}

/// <summary>
/// Explosive or incendiary fill chemistry controlling flash color, relative effectiveness,
/// soot/oxide smoke palette, and afterburning duration (spec 0057).
/// </summary>
public enum ExplosiveFillerKind : byte
{
    Tnt = 0,
    Amatol = 1,
    RdxCompB = 2,
    Aluminized = 3,
    ThermiteMagnesium = 4,
    HydrocarbonFuel = 5,
}

/// <summary>
/// Deterministic impact target medium governing ejecta tint, shock scour, crater style,
/// hydrodynamic water plume, and secondary fire eligibility (spec 0057).
/// </summary>
public enum ImpactMediumKind : byte
{
    SoilGrass = 0,
    DrySand = 1,
    Mud = 2,
    Snow = 3,
    ConcreteTarmac = 4,
    UrbanStructure = 5,
    ForestWoodland = 6,
    Water = 7,
    Air = 8,
}

/// <summary>
/// One store type (bomb, rocket or drop tank) as data. Every number is cited in
/// <see cref="Source"/> and in <c>game/assets/stores/stores.json</c>; the values are
/// engineering figures from the US/UK/German ordnance tables, not a test-derived model.
///
/// <para>Body axes are +X forward, +Y right, +Z down (the airframe convention). Mass is
/// the total store mass (body + filler + fuze); <see cref="ExplosiveMassKg"/> is the
/// filler that produces the blast. <see cref="ReferenceAreaM2"/> is the frontal area
/// used for both the attached drag (<c>D = q̄·CdAttached·A</c>) and the free-fall drag
/// (<c>a = ½ρV²·CdFreeFall·A / m</c>).</para>
/// </summary>
public sealed class StoreDefinition
{
    public required string Id { get; init; }
    public required string DisplayName { get; init; }
    public StoreKind Kind { get; init; } = StoreKind.Bomb;

    /// <summary>Total store mass (kg): body, filler and fuze.</summary>
    public double MassKg { get; init; }

    /// <summary>Frontal (reference) area for attached and free-fall drag (m²).</summary>
    public double ReferenceAreaM2 { get; init; }

    /// <summary>Drag coefficient while carried on the aircraft (streamlined, estimate).</summary>
    public double CdAttached { get; init; } = 0.30;

    /// <summary>Drag coefficient in free fall (tumbling, estimate).</summary>
    public double CdFreeFall { get; init; } = 0.70;

    public double LengthM { get; init; }
    public double DiameterM { get; init; }

    /// <summary>Optional visual-only dimensions/style for procedural ordnance (ADR-0030).</summary>
    public double? VisualLengthM { get; init; }
    public double? VisualBodyLengthM { get; init; }
    public double? VisualDiameterM { get; init; }
    public double? VisualWarheadDiameterM { get; init; }
    public double? VisualFinSpanM { get; init; }
    public double? VisualKopfringM { get; init; }
    public double? VisualLugSpacingM { get; init; }
    public string? VisualProfile { get; init; }
    public string? VisualPaintScheme { get; init; }

    /// <summary>Optional override for water-skip eligibility; null infers from warhead class.</summary>
    public bool? SkipCapable { get; init; }

    /// <summary>Minimum free-fall time (s) before impact fuze arms; 0 preserves legacy behaviour.</summary>
    public double ArmingVaneMinSeconds { get; init; }

    /// <summary>Explosive filler mass (kg); 0 for a drop tank. Drives the blast damage.</summary>
    public double ExplosiveMassKg { get; init; }

    /// <summary>Warhead/casing archetype driving blast &amp; visual phenomenology (spec 0057).</summary>
    public WarheadClass WarheadClass { get; init; } = WarheadClass.GeneralPurpose;

    /// <summary>Explosive/incendiary fill chemistry driving flash, smoke palette &amp; RE (spec 0057).</summary>
    public ExplosiveFillerKind ExplosiveFiller { get; init; } = ExplosiveFillerKind.Tnt;

    /// <summary>Blast damage radius (m); 0 for a drop tank.</summary>
    public double DamageRadiusM { get; init; }

    /// <summary>Fuze: <c>"impact"</c> (default) or <c>"impact+delay"</c> (a short delay).</summary>
    public string Fuze { get; init; } = "impact";

    /// <summary>Delay after impact before detonation (s); 0 for impact-only fuzes.</summary>
    public double FuzeDelaySeconds { get; init; }

    /// <summary>Rocket motor thrust (N); 0 for bombs and drop tanks.</summary>
    public double MotorThrustN { get; init; }

    /// <summary>Rocket motor burn time (s); 0 for bombs and drop tanks.</summary>
    public double MotorBurnSeconds { get; init; }

    /// <summary>
    /// Rocket propellant mass (kg); 0 for bombs and drop tanks. During the burn the
    /// rocket's mass falls linearly from <see cref="MassKg"/> to
    /// <c>MassKg − PropellantMassKg</c>, so the same thrust gives a rising acceleration
    /// (constant-thrust, linearly-decreasing-mass model — the standard solid-motor
    /// approximation). The total impulse is <c>MotorThrustN · MotorBurnSeconds</c>.
    /// </summary>
    public double PropellantMassKg { get; init; }

    /// <summary>Drop-tank fuel capacity (kg); 0 for bombs and rockets.</summary>
    public double FuelCapacityKg { get; init; }

    /// <summary>Aerial torpedo running &amp; release-envelope parameters (ADR-0075).</summary>
    public double TorpedoRunSpeedMs { get; init; }
    public double TorpedoRunDepthM { get; init; }
    public double TorpedoMaxRangeM { get; init; }
    public double TorpedoArmingDistanceM { get; init; }
    public double TorpedoMaxDropSpeedMs { get; init; }
    public double TorpedoMaxDropAltitudeM { get; init; }
    public double TorpedoMaxEntryPitchDeg { get; init; }
    public double TorpedoMaxDropBankDeg { get; init; }
    public double TorpedoProximityRadiusM { get; init; }

    /// <summary>Citation for every number above (handbook, table or page).</summary>
    public string Source { get; init; } = "";

    public bool IsDropTank => Kind == StoreKind.DropTank;
    public bool IsRocket => Kind == StoreKind.Rocket;
    public bool IsCargo => Kind == StoreKind.Cargo;
    public bool IsParatroop => Kind == StoreKind.Paratroop;
    public bool IsTorpedo => Kind == StoreKind.Torpedo;
    public bool IsNonExplosive => Kind is StoreKind.DropTank or StoreKind.Cargo or StoreKind.Paratroop;

    public double EffectiveVisualLengthM => VisualLengthM ?? LengthM;
    public double EffectiveVisualDiameterM => VisualDiameterM ?? DiameterM;

    public bool EffectiveSkipCapable => SkipCapable ?? (
        Kind == StoreKind.Bomb
        && WarheadClass is WarheadClass.GeneralPurpose
            or WarheadClass.MediumCapacity
            or WarheadClass.SemiArmorPiercing
            or WarheadClass.ArmorPiercing);

    public void Validate(string storeId)
    {
        if (MassKg <= 0.0)
        {
            throw new InvalidOperationException($"{storeId}: mass must be positive.");
        }

        bool isTransportPayload = Kind is StoreKind.Cargo or StoreKind.Paratroop;
        if (isTransportPayload)
        {
            if (!double.IsFinite(ReferenceAreaM2) || ReferenceAreaM2 < 0.0
                || !double.IsFinite(DiameterM) || DiameterM < 0.0
                || !double.IsFinite(LengthM) || LengthM < 0.0)
            {
                throw new InvalidOperationException($"{storeId}: reference area and dimensions must be finite and >= 0.");
            }
        }
        else if (ReferenceAreaM2 <= 0.0 || DiameterM <= 0.0 || LengthM <= 0.0)
        {
            throw new InvalidOperationException($"{storeId}: reference area and dimensions must be positive.");
        }

        if (CdAttached < 0.0 || CdFreeFall < 0.0)
        {
            throw new InvalidOperationException($"{storeId}: drag coefficients must be >= 0.");
        }

        if (Kind == StoreKind.DropTank)
        {
            if (FuelCapacityKg <= 0.0)
            {
                throw new InvalidOperationException($"{storeId}: a drop tank needs fuelCapacityKg > 0.");
            }
        }
        else if (isTransportPayload)
        {
            if (!double.IsFinite(ExplosiveMassKg) || ExplosiveMassKg < 0.0
                || !double.IsFinite(DamageRadiusM) || DamageRadiusM < 0.0)
            {
                throw new InvalidOperationException(
                    $"{storeId}: cargo/paratroop explosiveMassKg and damageRadiusM must be finite and >= 0.");
            }
        }
        else
        {
            if (ExplosiveMassKg <= 0.0 || DamageRadiusM <= 0.0)
            {
                throw new InvalidOperationException(
                    $"{storeId}: a bomb/rocket needs explosiveMassKg and damageRadiusM > 0.");
            }
        }

        if (Kind == StoreKind.Rocket && (MotorThrustN <= 0.0 || MotorBurnSeconds <= 0.0))
        {
            throw new InvalidOperationException($"{storeId}: a rocket needs motorThrustN and motorBurnSeconds > 0.");
        }

        if (Kind == StoreKind.Rocket && PropellantMassKg <= 0.0)
        {
            throw new InvalidOperationException($"{storeId}: a rocket needs propellantMassKg > 0.");
        }

        if (Kind == StoreKind.Rocket && PropellantMassKg >= MassKg)
        {
            throw new InvalidOperationException($"{storeId}: propellantMassKg must be < massKg.");
        }

        if (Kind == StoreKind.Torpedo)
        {
            if (TorpedoRunSpeedMs <= 0.0 || TorpedoMaxRangeM <= 0.0 || TorpedoRunDepthM <= 0.0)
            {
                throw new InvalidOperationException($"{storeId}: a torpedo needs positive run speed, depth, and max range.");
            }
            if (TorpedoArmingDistanceM < 0.0 || TorpedoMaxDropSpeedMs <= 0.0 || TorpedoMaxDropAltitudeM <= 0.0)
            {
                throw new InvalidOperationException($"{storeId}: a torpedo needs valid arming distance and drop envelope limits.");
            }
        }

        if (!double.IsFinite(ArmingVaneMinSeconds) || ArmingVaneMinSeconds < 0.0)
        {
            throw new InvalidOperationException($"{storeId}: armingVaneMinSeconds must be finite and >= 0.");
        }

        ValidateOptionalPositive(storeId, "visualLengthM", VisualLengthM);
        ValidateOptionalPositive(storeId, "visualBodyLengthM", VisualBodyLengthM);
        ValidateOptionalPositive(storeId, "visualDiameterM", VisualDiameterM);
        ValidateOptionalPositive(storeId, "visualWarheadDiameterM", VisualWarheadDiameterM);
        ValidateOptionalPositive(storeId, "visualFinSpanM", VisualFinSpanM);
        ValidateOptionalNonNegative(storeId, "visualKopfringM", VisualKopfringM);
        ValidateOptionalNonNegative(storeId, "visualLugSpacingM", VisualLugSpacingM);
    }

    private static void ValidateOptionalPositive(string storeId, string field, double? value)
    {
        if (value.HasValue && (!double.IsFinite(value.Value) || value.Value <= 0.0))
        {
            throw new InvalidOperationException($"{storeId}: {field} must be finite and > 0.");
        }
    }

    private static void ValidateOptionalNonNegative(string storeId, string field, double? value)
    {
        if (value.HasValue && (!double.IsFinite(value.Value) || value.Value < 0.0))
        {
            throw new InvalidOperationException($"{storeId}: {field} must be finite and >= 0.");
        }
    }
}