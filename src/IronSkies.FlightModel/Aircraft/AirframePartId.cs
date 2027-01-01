using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Canonical 32-part airframe hierarchy shared by simulation, network masks, and
/// client break-piece presentation (ADR-0017 §2, ADR-0020, ADR-0021).
/// </summary>
public enum AirframePartId : byte
{
    FuselageCenter = 0,
    FuselageFront = 1,
    FuselageRear = 2,
    Cockpit = 3,

    WingInnerL = 4,
    WingOuterL = 5,
    WingInnerR = 6,
    WingOuterR = 7,

    AileronL = 8,
    AileronR = 9,
    FlapL = 10,
    FlapR = 11,

    TailplaneL = 12,
    TailplaneR = 13,
    ElevatorL = 14,
    ElevatorR = 15,

    Fin = 16,
    Rudder = 17,

    Engine0 = 18,
    Engine1 = 19,
    Engine2 = 20,
    Engine3 = 21,

    Propeller0 = 22,
    Propeller1 = 23,
    Propeller2 = 24,
    Propeller3 = 25,

    GearMainL = 26,
    GearMainR = 27,
    GearTailOrNose = 28,

    FuelTankMain = 29,
    FuelTankWingL = 30,
    FuelTankWingR = 31,
}

/// <summary>Pilot physical status (ADR-0017 §2, ADR-0020).</summary>
public enum PilotCondition : byte
{
    Ok = 0,
    Wounded = 1,
    Killed = 2,
}

/// <summary>Graded pilot health status driving flight degradation, bleeding, AI RTB, and HUD cues.</summary>
public enum PilotHealthStatus : byte
{
    Healthy = 0,
    Wounded = 1,
    SeverelyWounded = 2,
    Incapacitated = 3,
}

/// <summary>Anatomical trauma channels affecting stick force, bleeding, and vision impairment.</summary>
[Flags]
public enum PilotTraumaFlags : byte
{
    None = 0,
    Limb = 1 << 0,
    Torso = 1 << 1,
    Head = 1 << 2,
    Thermal = 1 << 3,
}

/// <summary>Spatially routed per-axis control linkage run (Spec 0157).</summary>
public enum ControlRunAxis : byte
{
    Elevator = 0,
    Rudder = 1,
    AileronL = 2,
    AileronR = 3,
}

/// <summary>Mechanical integrity state of a routed control linkage (Spec 0157).</summary>
public enum ControlLinkageState : byte
{
    Intact = 0,
    Restricted = 1,
    Jammed = 2,
    Severed = 3,
}

/// <summary>Physical control linkage construction class (Spec 0157).</summary>
public enum ControlLinkageKind : byte
{
    Cable = 0,
    Pushrod = 1,
    Mixed = 2,
}

/// <summary>WW2 airframe structural archetype governing bending, torsion, and fatigue curves (Spec 0157).</summary>
public enum StructuralArchetype : byte
{
    SingleSparMetal = 0,
    MultiSparMetal = 1,
    HeavyTrussBomber = 2,
    GeodeticFabric = 3,
    WoodMonocoque = 4,
    LightAlloy = 5,
    EarlyJet = 6,
}

/// <summary>Zero-allocation deterministic simulation event bitflags for FX, audio, HUD, and MP (Specs 0157–0159).</summary>
[Flags]
public enum AirframeDamageEventFlags : uint
{
    None = 0u,
    SparYieldCrack = 1u << 0,
    FlutterOnset = 1u << 1,
    CableSnapped = 1u << 2,
    CoolantDepressurized = 1u << 3,
    CoolantFlashBoil = 1u << 4,
    OilPressureCritical = 1u << 5,
    PropGovernorRunaway = 1u << 6,
    CylinderKnockedOut = 1u << 7,
    CompressorSurgeDamage = 1u << 8,
    HypergolicDeflagration = 1u << 9,
    TailpipeFireIgnite = 1u << 10,
    FuelTankUllageExplosion = 1u << 11,
    FireIgnited = 1u << 12,
    FireExtinguishedByBlowout = 1u << 13,
    FireExtinguishedByAgent = 1u << 14,
    FirewallBreached = 1u << 15,
    AmmoCookOff = 1u << 16,
    PilotWounded = 1u << 17,
    PilotKilled = 1u << 18,
    BlastShockHit = 1u << 19,
    GroundImpactHit = 1u << 20,
    WaterImpactHit = 1u << 21,
}

/// <summary>
/// Progressive onboard equipment and system failures from hits or sustained fire (spec 0071).
/// </summary>
[Flags]
public enum EquipmentFailureFlags : ushort
{
    None           = 0,
    Electrical     = 1 << 0, // Gunsight reticle, nav/landing lights, powered electrics
    Hydraulics     = 1 << 1, // Landing gear hydraulics & flap/bomb-bay actuation
    Instruments    = 1 << 2, // Pitot/altimeter/attitude/compass gauges freeze or drop
    Radio          = 1 << 3, // Radio comms silenced / garbled
    GunsLeft       = 1 << 4, // Left wing gun bank jammed/disabled
    GunsRight      = 1 << 5, // Right wing gun bank jammed/disabled
    GunsNose       = 1 << 6, // Nose/cowl/centerline gun bank jammed/disabled
    ControlCables  = 1 << 7, // Fuselage control runs damaged -> progressive jam/free-float
    EngineControls = 1 << 8, // Throttle/mixture/radiator linkages stuck
    FuelTransfer   = 1 << 9, // Fuel pump / crossfeed damaged
    CockpitSmoke   = 1 << 10, // Persistent fuselage/cockpit fire smoke haze
}

/// <summary>
/// Static parent-child relationships, detachment cascade bitmasks, and break-piece
/// node naming for the 32 canonical parts. Zero allocations.
/// </summary>
public static class AirframePartHierarchy
{
    public const int PartCount = 32;

    private static readonly uint[] DescendantMasks = BuildDescendantMasks();

    public static uint Mask(AirframePartId part) => 1u << (int)part;

    /// <summary>Bitmask containing <paramref name="part"/> and all structural children.</summary>
    public static uint DescendantMaskOf(AirframePartId part) => DescendantMasks[(int)part];

    /// <summary>Fuselage half-width along +Y (m) derived from <c>FuselageCenter</c> volumes.</summary>
    public static double ResolveFuselageHalfWidthY(AirframeHitboxLayout layout)
    {
        double halfWidth = 0.0;
        DamagePartVolume[] volumes = layout.Volumes;
        for (int i = 0; i < volumes.Length; i++)
        {
            if (volumes[i].PartId == AirframePartId.FuselageCenter)
            {
                double hy = volumes[i].HalfExtentsBody.Y;
                if (hy > halfWidth)
                {
                    halfWidth = hy;
                }
            }
        }
        return DeterministicMath.Max(0.45, halfWidth);
    }

    /// <summary>Innermost lateral Y offset (m, positive) of <c>WingOuterL/R</c> volumes.</summary>
    public static double ResolveWingOuterStartY(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        double minEdge = double.PositiveInfinity;
        DamagePartVolume[] volumes = layout.Volumes;
        for (int i = 0; i < volumes.Length; i++)
        {
            AirframePartId id = volumes[i].PartId;
            if (id is AirframePartId.WingOuterL or AirframePartId.WingOuterR)
            {
                double edge = DeterministicMath.Max(0.0,
                    DeterministicMath.Abs(volumes[i].CenterBody.Y) - volumes[i].HalfExtentsBody.Y);
                if (edge < minEdge)
                {
                    minEdge = edge;
                }
            }
        }
        return double.IsFinite(minEdge) && minEdge > 0.0
            ? minEdge
            : DeterministicMath.Max(0.5, definition.WingSpanM * 0.25);
    }

    /// <summary>
    /// Returns the hosting wing panel (<c>WingInnerL</c> or <c>WingInnerR</c>) if an engine sits
    /// outboard of the fuselage half-width, or <c>null</c> for centerline/buried engines (Spec 0156).
    /// </summary>
    public static AirframePartId? EngineHostWing(EngineDefinition engine, double fuselageHalfWidthY)
    {
        double y = engine.PositionBody.Y;
        if (y < -fuselageHalfWidthY)
        {
            return AirframePartId.WingInnerL;
        }
        if (y > fuselageHalfWidthY)
        {
            return AirframePartId.WingInnerR;
        }
        return null;
    }

    /// <summary>
    /// Builds a per-aircraft detachment cascade table extending the static hierarchy so
    /// wing-mounted <c>Engine0..3</c> and their <c>Propeller0..3</c> detach with their host wing.
    /// </summary>
    public static uint[] BuildAircraftCascadeMasks(AircraftDefinition definition, AirframeHitboxLayout layout)
    {
        var masks = new uint[PartCount];
        for (int i = 0; i < PartCount; i++)
        {
            masks[i] = DescendantMasks[i];
        }

        double fuseHalfY = ResolveFuselageHalfWidthY(layout);
        EngineDefinition[] engines = definition.EngineUnits;
        int engineCount = engines.Length < AirframeDamageState.MaxEngines
            ? engines.Length
            : AirframeDamageState.MaxEngines;
        for (int e = 0; e < engineCount; e++)
        {
            AirframePartId engPart = (AirframePartId)((int)AirframePartId.Engine0 + e);
            uint engCascade = masks[(int)engPart];
            masks[(int)AirframePartId.FuselageCenter] |= engCascade;

            AirframePartId? hostWing = EngineHostWing(engines[e], fuseHalfY);
            if (hostWing is { } wing)
            {
                masks[(int)wing] |= engCascade;
            }
        }

        return masks;
    }

    public static AirframePartId? ParentOf(AirframePartId part) => part switch
    {
        AirframePartId.FuselageFront => AirframePartId.FuselageCenter,
        AirframePartId.FuselageRear => AirframePartId.FuselageCenter,
        AirframePartId.Cockpit => AirframePartId.FuselageCenter,
        AirframePartId.WingInnerL => AirframePartId.FuselageCenter,
        AirframePartId.WingInnerR => AirframePartId.FuselageCenter,
        AirframePartId.WingOuterL => AirframePartId.WingInnerL,
        AirframePartId.WingOuterR => AirframePartId.WingInnerR,
        AirframePartId.AileronL => AirframePartId.WingOuterL,
        AirframePartId.AileronR => AirframePartId.WingOuterR,
        AirframePartId.FlapL => AirframePartId.WingInnerL,
        AirframePartId.FlapR => AirframePartId.WingInnerR,
        AirframePartId.TailplaneL => AirframePartId.FuselageRear,
        AirframePartId.TailplaneR => AirframePartId.FuselageRear,
        AirframePartId.ElevatorL => AirframePartId.TailplaneL,
        AirframePartId.ElevatorR => AirframePartId.TailplaneR,
        AirframePartId.Fin => AirframePartId.FuselageRear,
        AirframePartId.Rudder => AirframePartId.Fin,
        AirframePartId.Propeller0 => AirframePartId.Engine0,
        AirframePartId.Propeller1 => AirframePartId.Engine1,
        AirframePartId.Propeller2 => AirframePartId.Engine2,
        AirframePartId.Propeller3 => AirframePartId.Engine3,
        AirframePartId.GearMainL => AirframePartId.WingInnerL,
        AirframePartId.GearMainR => AirframePartId.WingInnerR,
        AirframePartId.GearTailOrNose => AirframePartId.FuselageRear,
        AirframePartId.FuelTankMain => AirframePartId.FuselageCenter,
        AirframePartId.FuelTankWingL => AirframePartId.WingInnerL,
        AirframePartId.FuelTankWingR => AirframePartId.WingInnerR,
        _ => null,
    };

    public static bool IsControlSurface(AirframePartId part) => part is
        AirframePartId.AileronL or AirframePartId.AileronR or
        AirframePartId.FlapL or AirframePartId.FlapR or
        AirframePartId.ElevatorL or AirframePartId.ElevatorR or
        AirframePartId.Rudder;

    /// <summary>Compact 0..6 index for the 7 movable control surfaces, or -1 for non-movable parts.</summary>
    public static int MovableSurfaceIndex(AirframePartId part) => part switch
    {
        AirframePartId.AileronL => 0,
        AirframePartId.AileronR => 1,
        AirframePartId.FlapL => 2,
        AirframePartId.FlapR => 3,
        AirframePartId.ElevatorL => 4,
        AirframePartId.ElevatorR => 5,
        AirframePartId.Rudder => 6,
        _ => -1,
    };

    /// <summary>Inverse of <see cref="MovableSurfaceIndex"/> for indices 0..6.</summary>
    public static AirframePartId MovableSurfacePart(int index) => index switch
    {
        0 => AirframePartId.AileronL,
        1 => AirframePartId.AileronR,
        2 => AirframePartId.FlapL,
        3 => AirframePartId.FlapR,
        4 => AirframePartId.ElevatorL,
        5 => AirframePartId.ElevatorR,
        _ => AirframePartId.Rudder,
    };

    public static bool IsWingPanel(AirframePartId part) => part is
        AirframePartId.WingInnerL or AirframePartId.WingOuterL or
        AirframePartId.WingInnerR or AirframePartId.WingOuterR;

    public static bool IsFatalStructuralPart(AirframePartId part) => part is
        AirframePartId.FuselageCenter or AirframePartId.FuselageRear;

    public static string PartNodeName(AirframePartId part) => part switch
    {
        AirframePartId.FuselageFront => "Part_FuselageFront",
        AirframePartId.FuselageCenter => "Part_FuselageCenter",
        AirframePartId.FuselageRear => "Part_FuselageRear",
        AirframePartId.Cockpit => "Part_Cockpit",
        AirframePartId.WingInnerL => "Part_WingInnerL",
        AirframePartId.WingOuterL => "Part_WingOuterL",
        AirframePartId.WingInnerR => "Part_WingInnerR",
        AirframePartId.WingOuterR => "Part_WingOuterR",
        AirframePartId.AileronL => "Part_AileronL",
        AirframePartId.AileronR => "Part_AileronR",
        AirframePartId.FlapL => "Part_FlapL",
        AirframePartId.FlapR => "Part_FlapR",
        AirframePartId.TailplaneL => "Part_TailplaneL",
        AirframePartId.TailplaneR => "Part_TailplaneR",
        AirframePartId.ElevatorL => "Part_ElevatorL",
        AirframePartId.ElevatorR => "Part_ElevatorR",
        AirframePartId.Fin => "Part_Fin",
        AirframePartId.Rudder => "Part_Rudder",
        AirframePartId.Engine0 => "Part_Engine0",
        AirframePartId.Engine1 => "Part_Engine1",
        AirframePartId.Engine2 => "Part_Engine2",
        AirframePartId.Engine3 => "Part_Engine3",
        AirframePartId.Propeller0 => "Part_Propeller0",
        AirframePartId.Propeller1 => "Part_Propeller1",
        AirframePartId.Propeller2 => "Part_Propeller2",
        AirframePartId.Propeller3 => "Part_Propeller3",
        AirframePartId.GearMainL => "Part_GearMainL",
        AirframePartId.GearMainR => "Part_GearMainR",
        AirframePartId.GearTailOrNose => "Part_GearTailOrNose",
        AirframePartId.FuelTankMain => "Part_FuelTankMain",
        AirframePartId.FuelTankWingL => "Part_FuelTankWingL",
        AirframePartId.FuelTankWingR => "Part_FuelTankWingR",
        _ => "Part_Unknown",
    };

    public static string StubNodeName(AirframePartId part) => part switch
    {
        AirframePartId.FuselageRear => "Stub_FuselageRear",
        AirframePartId.WingInnerL => "Stub_WingInnerL",
        AirframePartId.WingOuterL => "Stub_WingOuterL",
        AirframePartId.WingInnerR => "Stub_WingInnerR",
        AirframePartId.WingOuterR => "Stub_WingOuterR",
        AirframePartId.TailplaneL => "Stub_TailplaneL",
        AirframePartId.TailplaneR => "Stub_TailplaneR",
        AirframePartId.Fin => "Stub_Fin",
        _ => "",
    };

    private static uint[] BuildDescendantMasks()
    {
        var masks = new uint[PartCount];
        for (int i = 0; i < PartCount; i++)
        {
            masks[i] = 1u << i;
        }

        // Propagate child bits up to parents (3 passes covers depth <= 4).
        for (int pass = 0; pass < 4; pass++)
        {
            for (int i = 0; i < PartCount; i++)
            {
                AirframePartId? parent = ParentOf((AirframePartId)i);
                if (parent is { } p)
                {
                    masks[(int)p] |= masks[i];
                }
            }
        }

        return masks;
    }
}
