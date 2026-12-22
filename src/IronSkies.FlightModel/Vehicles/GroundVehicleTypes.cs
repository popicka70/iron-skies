using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Vehicles;

public enum VehicleDomain : byte
{
    Road = 0,
    Rail = 1,
}

public enum VehicleCategory : byte
{
    CivilianCar = 0,
    StaffCar = 1,
    UtilityTruck = 2,
    FuelTanker = 3,
    PrimeMover = 4,
    HalfTrack = 5,
    ArmoredCar = 6,
    LightTank = 7,
    MediumTank = 8,
    HeavyTank = 9,
    Spaa = 10,
    SteamLocomotive = 11,
    Tender = 12,
    Boxcar = 13,
    PassengerCoach = 14,
    Flatbed = 15,
    FuelTankCar = 16,
    AmmoWagon = 17,
    FlakFlatcar = 18,
    ArmoredLocomotive = 19,
    ArmoredGunCar = 20,
}

public enum VehicleFaction : byte
{
    Axis = 0,
    Allies = 1,
    Neutral = 2,
}

public enum CargoHazardClass : byte
{
    None = 0,
    Fuel = 1,
    Ammunition = 2,
    Troops = 3,
    FlakMount = 4,
}

public enum VehicleDamageStage : byte
{
    Intact = 0,
    Immobilized = 1,
    Burning = 2,
    Wrecked = 3,
}

public enum VehicleHitboxZone : byte
{
    EngineOrBoiler = 0,
    HullOrCargo = 1,
    TurretOrAa = 2,
}

public enum VehicleAlertState : byte
{
    Normal = 0,
    UnderAttackHalted = 1,
    UnderAttackScattering = 2,
    EmergencyBraking = 3,
}

public enum VehicleHazardEventKind : byte
{
    FuelBleve = 0,
    AmmoCookoff = 1,
    SecondaryFire = 2,
}

/// <summary>Directional rolled homogeneous armour thickness (mm).</summary>
public readonly record struct ArmorSpec(double FrontMm, double SideMm, double RearMm, double TopMm);

/// <summary>
/// Self-contained hazard detonation metadata mirroring ADR-0037 <c>HazardPropertyProfile</c>
/// so Wave 2 integration routes cargo BLEVEs and cook-offs directly without catalog churn.
/// </summary>
public readonly record struct HazardMetadata(
    double EquivalentTntKg,
    double BleveDelayMinS,
    double BleveDelayMaxS,
    double CookoffRadiusM,
    string SmokePlumeKind,
    bool AllowCannonIncendiary,
    string HazardProfileId = "");

/// <summary>Oriented local hitbox box relative to the vehicle/car centre.</summary>
public readonly record struct VehicleHitbox(
    VehicleHitboxZone Zone,
    double CenterX,
    double CenterY,
    double CenterZ,
    double HalfX,
    double HalfY,
    double HalfZ,
    double ArmorScale = 1.0);

/// <summary>Immutable vehicle or rolling-stock archetype loaded from JSON.</summary>
public sealed class VehicleArchetype
{
    public required string Id { get; init; }
    public required string Name { get; init; }
    public required VehicleDomain Domain { get; init; }
    public required VehicleCategory Category { get; init; }
    public required VehicleFaction Faction { get; init; }
    public MissionDate? ActiveFrom { get; init; }
    public MissionDate? ActiveTo { get; init; }

    public double LengthM { get; init; }
    public double WidthM { get; init; }
    public double HeightM { get; init; }
    public double MassKg { get; init; }
    public double MaxSpeedMs { get; init; }
    public double PowerKw { get; init; }
    public double MaxAccelMs2 { get; init; }
    public double MaxBrakeDecelMs2 { get; init; }

    // Rail-specific parameters (ignored for road archetypes).
    public double TractiveEffortN { get; init; }
    public double AirBrakeDecelMs2 { get; init; }
    public double BogieHalfWheelbaseM { get; init; }
    public double CouplerGapM { get; init; }
    public ushort GaugeMm { get; init; } = 1435;

    public ArmorSpec Armor { get; init; }
    public double StructuralHp { get; init; }
    public double EngineHp { get; init; }
    public CargoHazardClass CargoHazard { get; init; }
    public string AaaMountId { get; init; } = string.Empty;
    public HazardMetadata Hazard { get; init; } = new(0.0, 0.0, 0.0, 0.0, "none", false);
    public string WreckVariant { get; init; } = "default_wreck";
    /// <summary>
    /// Optional <c>res://</c> path to an authored 3D GLB model (railcar forward +X, up +Y,
    /// wheel treads at Y = 0). Empty falls back to procedural geometry.
    /// </summary>
    public string ModelPath { get; init; } = string.Empty;
    public required VehicleHitbox[] Hitboxes { get; init; }

    public bool IsSoftTarget => Armor.SideMm <= 4.0 && Armor.FrontMm <= 6.0;
    public bool IsArmored => Armor.FrontMm >= 15.0 || Armor.SideMm >= 10.0;
    public bool IsLocomotive => Category is VehicleCategory.SteamLocomotive or VehicleCategory.ArmoredLocomotive;

    public bool IsActiveOn(MissionDate? date)
    {
        if (date is null) return true;
        MissionDate d = date.Value;
        if (ActiveFrom is not null && d.CompareTo(ActiveFrom.Value) < 0) return false;
        if (ActiveTo is not null && d.CompareTo(ActiveTo.Value) > 0) return false;
        return true;
    }
}

/// <summary>Compact road span matching ADR-0036 <c>ISRD</c> v1 segments for arc-length traversal.</summary>
public readonly record struct RoadEdgeSpan(
    ulong EdgeId,
    double StartEastM,
    double StartNorthM,
    double EndEastM,
    double EndNorthM,
    double SpeedLimitMs,
    ulong BridgeStructureId = 0,
    double WidthM = 0.0,
    double StartHeightM = 0.0,
    double EndHeightM = 0.0,
    double StartBankM = 0.0,
    double EndBankM = 0.0)
{
    /// <summary>True when the span carries the drawn road surface; otherwise vehicles use the ground.</summary>
    public bool HasSurface => WidthM > 0.0;

    public double LengthM
    {
        get
        {
            double de = EndEastM - StartEastM;
            double dn = EndNorthM - StartNorthM;
            return DeterministicMath.Sqrt(de * de + dn * dn);
        }
    }
}

/// <summary>Fixed-ring event emitted when fuel/ammo cargo enters BLEVE or cook-off detonation.</summary>
public readonly record struct VehicleHazardEvent(
    uint EntityId,
    int CarIndex,
    VehicleHazardEventKind Kind,
    Vec3 Position,
    double EquivalentTntKg,
    double CookoffRadiusM,
    ulong Seed);

/// <summary>Fixed-ring event emitted when a steam locomotive boiler is ruptured.</summary>
public readonly record struct BoilerRuptureEvent(
    uint ConsistId,
    int CarIndex,
    Vec3 Position,
    Vec3 ForwardDir,
    double SteamPressureRatio);

/// <summary>Mutable per-vehicle or per-car damage state (value struct, zero allocations).</summary>
public struct VehicleDamageState
{
    public VehicleDamageStage Stage;
    public double StructuralHp;
    public double EngineHp;
    public double BurningTimerS;
    public double HazardCountdownS;
    public double FlakSuppressionS;
    public bool BoilerRuptured;
    public bool FlakDestroyed;
    public bool HazardTriggered;
    public bool DerailImpulsePending;
    public double LastBlastImpulse;

    public static VehicleDamageState CreateFrom(VehicleArchetype archetype) => new()
    {
        Stage = VehicleDamageStage.Intact,
        StructuralHp = archetype.StructuralHp,
        EngineHp = archetype.EngineHp,
        BurningTimerS = 0.0,
        HazardCountdownS = -1.0,
        FlakSuppressionS = 0.0,
        BoilerRuptured = false,
        FlakDestroyed = false,
        HazardTriggered = false,
        DerailImpulsePending = false,
        LastBlastImpulse = 0.0,
    };

    public readonly bool IsDestroyed => Stage == VehicleDamageStage.Wrecked;
    public readonly bool CanMove => Stage == VehicleDamageStage.Intact && !BoilerRuptured;
}
