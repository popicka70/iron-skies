using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>Typed internal/external propulsion &amp; fluid subsystem routed without widening the 32-part mask (Spec 0158).</summary>
public enum DamageSubSystem : byte
{
    None = 0,
    Radiator = 1,
    CoolantHeader = 2,
    OilCooler = 3,
    OilTank = 4,
    DropTank = 5,
}

/// <summary>One body-frame oriented box hitbox volume belonging to a canonical airframe part or typed subsystem.</summary>
public readonly record struct DamagePartVolume(
    AirframePartId PartId,
    Vec3 CenterBody,
    Vec3 HalfExtentsBody,
    double ArmorMmRha,
    double StructuralHp,
    bool IsSpar,
    bool SelfSealing,
    double MassFraction,
    double LiftShare,
    double StabilityShare,
    DamageSubSystem SubSystem = DamageSubSystem.None,
    int SubSystemIndex = -1);

/// <summary>
/// Multi-layer structural &amp; internal-system hitbox layout for an aircraft (ADR-0017 §2, ADR-0020).
/// Built once from <see cref="AircraftDefinition"/> geometry; the aircraft's optional <c>damage.json</c>
/// (<see cref="AircraftDefinition.DamageVolumes"/>) replaces the generic position, size or strength of a part and can
/// give a part several volumes, for example twin fins. The volumes of one part stand next to each other, and together
/// they are one part: one strength, damaged once by a round (<c>BallisticHitResolver</c>).
/// </summary>
public sealed class AirframeHitboxLayout
{
    public DamagePartVolume[] Volumes { get; }

    /// <summary>
    /// Typed propulsion/fluid subsystem hitboxes (<see cref="DamageSubSystem.Radiator"/>,
    /// <see cref="DamageSubSystem.CoolantHeader"/>, <see cref="DamageSubSystem.OilCooler"/>,
    /// <see cref="DamageSubSystem.OilTank"/>) routed to parent engine channels without widening the 32-part mask (Spec 0158).
    /// </summary>
    public DamagePartVolume[] SubSystemVolumes { get; }

    /// <summary>
    /// One entry per part at its generic station: where the mass of a lost part is taken from. <c>damage.json</c> only
    /// says where a round hits, so it cannot change the flight of the aircraft.
    /// </summary>
    public DamagePartVolume[] MassParts { get; }

    public double BoundingRadiusM { get; }

    public AirframeHitboxLayout(
        DamagePartVolume[] volumes,
        double boundingRadiusM,
        DamagePartVolume[]? massParts = null,
        DamagePartVolume[]? subSystemVolumes = null)
    {
        Volumes = volumes;
        BoundingRadiusM = boundingRadiusM;
        MassParts = massParts ?? volumes;
        SubSystemVolumes = subSystemVolumes ?? Array.Empty<DamagePartVolume>();
    }

    public static AirframeHitboxLayout FromDefinition(AircraftDefinition d)
    {
        double halfSpan = DeterministicMath.Max(4.0, d.WingSpanM * 0.5);
        double chord = DeterministicMath.Max(1.2, d.MeanChordM);
        double length = d.FuselageLengthM > 1.0 ? d.FuselageLengthM : chord * 4.5;
        bool isHeavy = d.EmptyMassKg >= 10_000.0;
        bool isTwin = d.EngineCount >= 2 && !isHeavy;

        double fuseRadius = isHeavy ? 1.15 : (isTwin ? 0.72 : 0.48);
        double hpScale = isHeavy ? 3.2 : (isTwin ? 1.7 : 1.0);
        double wingThick = isHeavy ? 0.28 : 0.14;
        double rootArmor = isHeavy ? 2.8 : 1.8;

        var list = new List<DamagePartVolume>(24);

        // Fuselage & cockpit
        list.Add(new DamagePartVolume(AirframePartId.FuselageCenter,
            new Vec3(0.0, 0.0, 0.0), new Vec3(length * 0.18, fuseRadius, fuseRadius),
            rootArmor, 180.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.22, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.FuselageFront,
            new Vec3(length * 0.26, 0.0, 0.0), new Vec3(length * 0.14, fuseRadius * 0.85, fuseRadius * 0.85),
            rootArmor, 130.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.10, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.FuselageRear,
            new Vec3(-length * 0.30, 0.0, -0.05), new Vec3(length * 0.20, fuseRadius * 0.65, fuseRadius * 0.70),
            rootArmor * 0.8, 130.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.08, LiftShare: 0.0, StabilityShare: 0.35));
        list.Add(new DamagePartVolume(AirframePartId.Cockpit,
            new Vec3(isHeavy ? length * 0.30 : 0.15, 0.0, -fuseRadius * 0.55),
            new Vec3(0.75, 0.42, 0.45),
            9.5, 65.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.03, LiftShare: 0.0, StabilityShare: 0.0));

        // Inner and outer wings + control surfaces
        double innerMidY = halfSpan * 0.28;
        double innerHalfY = halfSpan * 0.22;
        double outerMidY = halfSpan * 0.72;
        double outerHalfY = halfSpan * 0.24;

        list.Add(new DamagePartVolume(AirframePartId.WingInnerL,
            new Vec3(0.10, -innerMidY, 0.05), new Vec3(chord * 0.52, innerHalfY, wingThick),
            rootArmor, 145.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.10, LiftShare: 0.30, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.WingInnerR,
            new Vec3(0.10, innerMidY, 0.05), new Vec3(chord * 0.52, innerHalfY, wingThick),
            rootArmor, 145.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.10, LiftShare: 0.30, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.WingOuterL,
            new Vec3(-0.05, -outerMidY, -0.05), new Vec3(chord * 0.38, outerHalfY, wingThick * 0.75),
            rootArmor * 0.75, 95.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.06, LiftShare: 0.20, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.WingOuterR,
            new Vec3(-0.05, outerMidY, -0.05), new Vec3(chord * 0.38, outerHalfY, wingThick * 0.75),
            rootArmor * 0.75, 95.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.06, LiftShare: 0.20, StabilityShare: 0.0));

        list.Add(new DamagePartVolume(AirframePartId.AileronL,
            new Vec3(-chord * 0.42, -outerMidY, -0.05), new Vec3(chord * 0.14, outerHalfY * 0.85, wingThick * 0.55),
            0.8, 28.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.01, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.AileronR,
            new Vec3(-chord * 0.42, outerMidY, -0.05), new Vec3(chord * 0.14, outerHalfY * 0.85, wingThick * 0.55),
            0.8, 28.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.01, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.FlapL,
            new Vec3(-chord * 0.42, -innerMidY, 0.06), new Vec3(chord * 0.15, innerHalfY * 0.85, wingThick * 0.55),
            0.8, 30.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.01, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.FlapR,
            new Vec3(-chord * 0.42, innerMidY, 0.06), new Vec3(chord * 0.15, innerHalfY * 0.85, wingThick * 0.55),
            0.8, 30.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.01, LiftShare: 0.0, StabilityShare: 0.0));

        // Empennage
        double tailX = -length * 0.50;
        double tailSpanHalf = halfSpan * 0.28;
        list.Add(new DamagePartVolume(AirframePartId.TailplaneL,
            new Vec3(tailX, -tailSpanHalf * 0.5, -0.15), new Vec3(chord * 0.30, tailSpanHalf * 0.5, 0.09),
            1.2, 55.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.02, LiftShare: 0.0, StabilityShare: 0.5));
        list.Add(new DamagePartVolume(AirframePartId.TailplaneR,
            new Vec3(tailX, tailSpanHalf * 0.5, -0.15), new Vec3(chord * 0.30, tailSpanHalf * 0.5, 0.09),
            1.2, 55.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.02, LiftShare: 0.0, StabilityShare: 0.5));
        list.Add(new DamagePartVolume(AirframePartId.ElevatorL,
            new Vec3(tailX - chord * 0.30, -tailSpanHalf * 0.5, -0.15), new Vec3(chord * 0.13, tailSpanHalf * 0.45, 0.07),
            0.8, 25.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.008, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.ElevatorR,
            new Vec3(tailX - chord * 0.30, tailSpanHalf * 0.5, -0.15), new Vec3(chord * 0.13, tailSpanHalf * 0.45, 0.07),
            0.8, 25.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.008, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.Fin,
            new Vec3(tailX, 0.0, -0.85), new Vec3(chord * 0.34, 0.10, 0.70),
            1.2, 60.0 * hpScale, IsSpar: true, SelfSealing: false, MassFraction: 0.015, LiftShare: 0.0, StabilityShare: 1.0));
        list.Add(new DamagePartVolume(AirframePartId.Rudder,
            new Vec3(tailX - chord * 0.34, 0.0, -0.85), new Vec3(chord * 0.14, 0.08, 0.65),
            0.8, 28.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.007, LiftShare: 0.0, StabilityShare: 0.0));

        // Engines & propellers
        EngineDefinition[] engines = d.EngineUnits;
        int engineCount = System.Math.Min(engines.Length, AirframeDamageState.MaxEngines);
        for (int e = 0; e < engineCount; e++)
        {
            Vec3 pos = engines[e].PositionBody;
            if (pos == Vec3.Zero && engineCount == 1)
            {
                pos = new Vec3(length * 0.25, 0.0, 0.0);
            }
            list.Add(new DamagePartVolume((AirframePartId)((int)AirframePartId.Engine0 + e),
                pos, new Vec3(0.85, 0.55, 0.55),
                6.0, 95.0 * (isHeavy ? 1.5 : 1.0), IsSpar: false, SelfSealing: false, MassFraction: 0.12 / engineCount, LiftShare: 0.0, StabilityShare: 0.0));
        }

        for (int e = 0; e < engineCount; e++)
        {
            if (engines[e].IsDirectThrust)
            {
                continue;
            }
            Vec3 pos = engines[e].PositionBody;
            if (pos == Vec3.Zero && engineCount == 1)
            {
                pos = new Vec3(length * 0.25, 0.0, 0.0);
            }
            double propDia = engines[e].PropellerDiameterM > 0.5 ? engines[e].PropellerDiameterM : 3.0;
            double hubR = DeterministicMath.Clamp(propDia * 0.14, 0.24, 0.42);
            list.Add(new DamagePartVolume((AirframePartId)((int)AirframePartId.Propeller0 + e),
                new Vec3(pos.X + 0.95, pos.Y, pos.Z), new Vec3(0.14, hubR, hubR),
                3.5, 45.0 * (isHeavy ? 1.3 : 1.0), IsSpar: false, SelfSealing: false, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }

        // Landing gear legs (compact wheel-bay/strut volumes derived from gear[])
        AddGenericGearVolumes(list, d, hpScale);

        // Fuel tanks: driven strictly by aircraft.json fuelTanks[] when present (no phantom wing tanks on fuselage-only fighters).
        AddGenericFuelTankVolumes(list, d, fuseRadius, innerMidY, innerHalfY, wingThick, hpScale);

        DamagePartVolume[] massParts = list.ToArray();
        ApplyOverrides(list, d.DamageVolumes);

        var subSystems = BuildSubSystemVolumes(d, list, engineCount);

        double maxRadiusSq = 0.0;
        for (int i = 0; i < list.Count; i++)
        {
            Vec3 corner = new(
                DeterministicMath.Abs(list[i].CenterBody.X) + list[i].HalfExtentsBody.X,
                DeterministicMath.Abs(list[i].CenterBody.Y) + list[i].HalfExtentsBody.Y,
                DeterministicMath.Abs(list[i].CenterBody.Z) + list[i].HalfExtentsBody.Z);
            if (corner.LengthSquared > maxRadiusSq)
            {
                maxRadiusSq = corner.LengthSquared;
            }
        }
        for (int i = 0; i < subSystems.Length; i++)
        {
            Vec3 corner = new(
                DeterministicMath.Abs(subSystems[i].CenterBody.X) + subSystems[i].HalfExtentsBody.X,
                DeterministicMath.Abs(subSystems[i].CenterBody.Y) + subSystems[i].HalfExtentsBody.Y,
                DeterministicMath.Abs(subSystems[i].CenterBody.Z) + subSystems[i].HalfExtentsBody.Z);
            if (corner.LengthSquared > maxRadiusSq)
            {
                maxRadiusSq = corner.LengthSquared;
            }
        }

        return new AirframeHitboxLayout(list.ToArray(), DeterministicMath.Sqrt(maxRadiusSq) + 0.5, massParts, subSystems);
    }

    private static void AddGenericGearVolumes(List<DamagePartVolume> list, AircraftDefinition d, double hpScale)
    {
        GearLeg? mainL = null;
        GearLeg? mainR = null;
        GearLeg? centerLeg = null;
        for (int i = 0; i < d.GearLegs.Length; i++)
        {
            GearLeg leg = d.GearLegs[i];
            if (leg.ContactBody.Y < -0.20)
            {
                mainL ??= leg;
            }
            else if (leg.ContactBody.Y > 0.20)
            {
                mainR ??= leg;
            }
            else
            {
                centerLeg ??= leg;
            }
        }

        if (mainL is { } ml)
        {
            double z = ml.Retractable ? DeterministicMath.Min(0.35, ml.ContactBody.Z * 0.28) : ml.ContactBody.Z * 0.65;
            double hz = ml.Retractable ? 0.16 : 0.34;
            list.Add(new DamagePartVolume(AirframePartId.GearMainL,
                new Vec3(ml.ContactBody.X, ml.ContactBody.Y, z), new Vec3(0.28, 0.22, hz),
                3.0, 55.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }

        if (mainR is { } mr)
        {
            double z = mr.Retractable ? DeterministicMath.Min(0.35, mr.ContactBody.Z * 0.28) : mr.ContactBody.Z * 0.65;
            double hz = mr.Retractable ? 0.16 : 0.34;
            list.Add(new DamagePartVolume(AirframePartId.GearMainR,
                new Vec3(mr.ContactBody.X, mr.ContactBody.Y, z), new Vec3(0.28, 0.22, hz),
                3.0, 55.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }

        if (centerLeg is { } cl)
        {
            double z = cl.Retractable ? DeterministicMath.Min(0.35, cl.ContactBody.Z * 0.32) : cl.ContactBody.Z * 0.65;
            list.Add(new DamagePartVolume(AirframePartId.GearTailOrNose,
                new Vec3(cl.ContactBody.X, 0.0, z), new Vec3(0.22, 0.14, 0.18),
                2.5, 40.0 * hpScale, IsSpar: false, SelfSealing: false, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }
    }

    private static void AddGenericFuelTankVolumes(
        List<DamagePartVolume> list,
        AircraftDefinition d,
        double fuseRadius,
        double innerMidY,
        double innerHalfY,
        double wingThick,
        double hpScale)
    {
        if (d.FuelTanks is not { Length: > 0 } tanks)
        {
            bool legacySeal = d.EmptyMassKg > 2000.0 && !string.Equals(d.Id, "ju52-3m", StringComparison.Ordinal);
            list.Add(new DamagePartVolume(AirframePartId.FuelTankMain,
                new Vec3(0.30, 0.0, 0.05), new Vec3(0.70, fuseRadius * 0.65, 0.35),
                1.5, 45.0 * hpScale, IsSpar: false, SelfSealing: legacySeal, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
            list.Add(new DamagePartVolume(AirframePartId.FuelTankWingL,
                new Vec3(0.15, -innerMidY, 0.05), new Vec3(0.45, innerHalfY * 0.65, wingThick * 0.8),
                1.2, 40.0 * hpScale, IsSpar: false, SelfSealing: legacySeal, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
            list.Add(new DamagePartVolume(AirframePartId.FuelTankWingR,
                new Vec3(0.15, innerMidY, 0.05), new Vec3(0.45, innerHalfY * 0.65, wingThick * 0.8),
                1.2, 40.0 * hpScale, IsSpar: false, SelfSealing: legacySeal, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
            return;
        }

        bool hasMain = false, hasWingL = false, hasWingR = false;
        bool sealMain = false, sealWingL = false, sealWingR = false;
        for (int i = 0; i < tanks.Length; i++)
        {
            int zone = ResolveTankZoneIndex(tanks[i], fuseRadius);
            bool seal = tanks[i].EffectiveSelfSealing;
            if (zone == 0) { hasMain = true; sealMain |= seal; }
            else if (zone == 1) { hasWingL = true; sealWingL |= seal; }
            else if (zone == 2) { hasWingR = true; sealWingR |= seal; }
        }

        if (hasMain)
        {
            list.Add(new DamagePartVolume(AirframePartId.FuelTankMain,
                new Vec3(0.30, 0.0, 0.05), new Vec3(0.70, fuseRadius * 0.65, 0.35),
                1.5, 45.0 * hpScale, IsSpar: false, SelfSealing: sealMain, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }
        if (hasWingL)
        {
            list.Add(new DamagePartVolume(AirframePartId.FuelTankWingL,
                new Vec3(0.15, -innerMidY, 0.05), new Vec3(0.45, innerHalfY * 0.65, wingThick * 0.8),
                1.2, 40.0 * hpScale, IsSpar: false, SelfSealing: sealWingL, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }
        if (hasWingR)
        {
            list.Add(new DamagePartVolume(AirframePartId.FuelTankWingR,
                new Vec3(0.15, innerMidY, 0.05), new Vec3(0.45, innerHalfY * 0.65, wingThick * 0.8),
                1.2, 40.0 * hpScale, IsSpar: false, SelfSealing: sealWingR, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        }
    }

    internal static int ResolveTankZoneIndex(in FuelTank tank, double fuseHalfY)
    {
        if (tank.ZoneIndex is >= 0 and < AirframeDamageState.MaxFuelZones)
        {
            return tank.ZoneIndex;
        }
        if (tank.ArmBody.Y < -fuseHalfY)
        {
            return 1;
        }
        if (tank.ArmBody.Y > fuseHalfY)
        {
            return 2;
        }
        return 0;
    }

    private static DamagePartVolume[] BuildSubSystemVolumes(
        AircraftDefinition d, List<DamagePartVolume> canonicalVolumes, int engineCount)
    {
        if (d.DamageSubSystemVolumes is { Length: > 0 } custom)
        {
            var arr = new DamagePartVolume[custom.Length];
            for (int i = 0; i < custom.Length; i++)
            {
                DamageSubSystemVolumeOverride ov = custom[i];
                arr[i] = new DamagePartVolume(
                    ov.PartId,
                    ov.CenterBody,
                    ov.HalfExtentsBody,
                    ov.ArmorMmRha ?? 1.5,
                    ov.StructuralHp ?? 28.0,
                    IsSpar: false,
                    SelfSealing: false,
                    MassFraction: 0.0,
                    LiftShare: 0.0,
                    StabilityShare: 0.0,
                    SubSystem: ov.SubSystem,
                    SubSystemIndex: ov.EngineIndex);
            }
            return arr;
        }

        var subs = new List<DamagePartVolume>(engineCount * 4);
        EngineDefinition[] engines = d.EngineUnits;
        for (int e = 0; e < engineCount; e++)
        {
            AirframePartId engPart = (AirframePartId)((int)AirframePartId.Engine0 + e);
            DamagePartVolume engVol = default;
            bool foundEng = false;
            for (int k = 0; k < canonicalVolumes.Count; k++)
            {
                if (canonicalVolumes[k].PartId == engPart)
                {
                    engVol = canonicalVolumes[k];
                    foundEng = true;
                    break;
                }
            }
            if (!foundEng)
            {
                continue;
            }

            Vec3 c = engVol.CenterBody;
            Vec3 h = engVol.HalfExtentsBody;
            CoolingType cooling = engines[e].CoolingType;
            if (cooling == CoolingType.Liquid)
            {
                // Under-wing / belly / chin radiator core
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X - h.X * 0.45, c.Y, c.Z + h.Z * 0.90),
                    new Vec3(DeterministicMath.Max(0.22, h.X * 0.40), DeterministicMath.Max(0.20, h.Y * 0.72), 0.14),
                    1.2, 25.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.Radiator, e));
                // Upper-forward coolant expansion header tank
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X + h.X * 0.35, c.Y, c.Z - h.Z * 0.55),
                    new Vec3(0.20, DeterministicMath.Max(0.18, h.Y * 0.55), 0.14),
                    2.0, 30.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.CoolantHeader, e));
                // Lower oil cooler
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X + h.X * 0.15, c.Y, c.Z + h.Z * 0.65),
                    new Vec3(0.24, DeterministicMath.Max(0.18, h.Y * 0.55), 0.12),
                    1.5, 25.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.OilCooler, e));
                // Aft oil reservoir tank ahead of firewall
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X - h.X * 0.65, c.Y, c.Z + h.Z * 0.10),
                    new Vec3(0.22, DeterministicMath.Max(0.20, h.Y * 0.62), DeterministicMath.Max(0.18, h.Z * 0.55)),
                    2.5, 35.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.OilTank, e));
            }
            else if (cooling == CoolingType.AirRadial)
            {
                // Front annular / lower nacelle oil cooler (zero radiator / coolant header!)
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X + h.X * 0.45, c.Y, c.Z + h.Z * 0.40),
                    new Vec3(0.22, DeterministicMath.Max(0.22, h.Y * 0.65), 0.15),
                    1.8, 28.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.OilCooler, e));
                // Accessory-section oil tank
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X - h.X * 0.60, c.Y, c.Z + h.Z * 0.08),
                    new Vec3(0.22, DeterministicMath.Max(0.20, h.Y * 0.62), DeterministicMath.Max(0.18, h.Z * 0.55)),
                    2.5, 35.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.OilTank, e));
            }
            else if (cooling == CoolingType.AxialJet)
            {
                // Nose-bullet / bearing oil reservoir (zero liquid coolant loop)
                subs.Add(new DamagePartVolume(engPart,
                    new Vec3(c.X + h.X * 0.40, c.Y, c.Z),
                    new Vec3(0.26, DeterministicMath.Max(0.16, h.Y * 0.50), DeterministicMath.Max(0.16, h.Z * 0.50)),
                    1.8, 25.0, false, false, 0.0, 0.0, 0.0, DamageSubSystem.OilTank, e));
            }
        }

        return subs.ToArray();
    }

    /// <summary>Reads the text of a <c>damage.json</c>. Fails on an unknown part or a volume without size.</summary>
    public static DamageVolumeOverride[] ParseOverrides(string json) => ParseProfile(json).Volumes;

    /// <summary>
    /// Reads a <c>damage.json</c> including structural archetype, Davis wing override, cable redundancy,
    /// control linkage construction, and per-part volume/armor/HP overrides (Spec 0157).
    /// </summary>
    public static DamageProfileData ParseProfile(string json)
    {
        DamageOverrideDto dto = JsonSerializer.Deserialize(json, DamageJsonContext.Default.DamageOverrideDto)
            ?? throw new InvalidDataException("damage.json: empty document");

        StructuralArchetype? archetype = string.IsNullOrWhiteSpace(dto.StructuralArchetype)
            ? null
            : StructuralArchetypeCurves.ParseArchetype(dto.StructuralArchetype);
        ControlLinkageKind? linkageKind = string.IsNullOrWhiteSpace(dto.ControlLinkageType)
            ? null
            : StructuralArchetypeCurves.ParseLinkageKind(dto.ControlLinkageType);

        int[]? redundancy = null;
        if (dto.CableRedundancy is { } cr)
        {
            if (cr.Length != 3 || cr[0] < 1 || cr[0] > 4 || cr[1] < 1 || cr[1] > 4 || cr[2] < 1 || cr[2] > 4)
            {
                throw new InvalidDataException("damage.json: cableRedundancy must be [elev, rud, ail] in [1, 4]");
            }
            redundancy = [cr[0], cr[1], cr[2]];
        }

        DamageSubSystemVolumeOverride[]? subSystems = ParseSubSystemOverrides(dto.SubSystemVolumes);

        if (dto.Volumes is not { Length: > 0 })
        {
            return new DamageProfileData([], archetype, dto.DavisWingOverride, redundancy, linkageKind, subSystems);
        }

        var result = new DamageVolumeOverride[dto.Volumes.Length];
        for (int i = 0; i < result.Length; i++)
        {
            DamageVolumeOverrideDto v = dto.Volumes[i];
            if (!Enum.TryParse(v.PartId, ignoreCase: true, out AirframePartId part) || !Enum.IsDefined(part))
            {
                throw new InvalidDataException($"damage.json: unknown partId '{v.PartId}'");
            }

            Vec3? half = ReadVector(v.HalfExtents, part, "halfExtents");
            if (half is { } h && !(h.X > 0.0 && h.Y > 0.0 && h.Z > 0.0))
            {
                throw new InvalidDataException($"damage.json: {part} halfExtents must be positive");
            }

            result[i] = new DamageVolumeOverride(
                part, ReadVector(v.Center, part, "center"), half, v.ArmorMmRha, v.StructuralHp, v.SelfSealing);
        }

        return new DamageProfileData(result, archetype, dto.DavisWingOverride, redundancy, linkageKind, subSystems);
    }

    private static DamageSubSystemVolumeOverride[]? ParseSubSystemOverrides(DamageSubSystemVolumeDto[]? rows)
    {
        if (rows is not { Length: > 0 })
        {
            return null;
        }

        var result = new DamageSubSystemVolumeOverride[rows.Length];
        for (int i = 0; i < rows.Length; i++)
        {
            DamageSubSystemVolumeDto v = rows[i];
            if (!Enum.TryParse(v.PartId, ignoreCase: true, out AirframePartId part) || !Enum.IsDefined(part))
            {
                throw new InvalidDataException($"damage.json: unknown subSystemVolumes[{i}].partId '{v.PartId}'");
            }
            if (!Enum.TryParse(v.SubSystem, ignoreCase: true, out DamageSubSystem sub) || !Enum.IsDefined(sub) || sub == DamageSubSystem.None)
            {
                throw new InvalidDataException($"damage.json: unknown subSystemVolumes[{i}].subSystem '{v.SubSystem}'");
            }
            Vec3 center = ReadVector(v.Center, part, "center")
                ?? throw new InvalidDataException($"damage.json: subSystemVolumes[{i}] missing center");
            Vec3 half = ReadVector(v.HalfExtents, part, "halfExtents")
                ?? throw new InvalidDataException($"damage.json: subSystemVolumes[{i}] missing halfExtents");
            if (!(half.X > 0.0 && half.Y > 0.0 && half.Z > 0.0))
            {
                throw new InvalidDataException($"damage.json: subSystemVolumes[{i}] halfExtents must be positive");
            }
            int engIdx = v.EngineIndex ?? (part is >= AirframePartId.Engine0 and <= AirframePartId.Engine3
                ? (int)part - (int)AirframePartId.Engine0
                : 0);
            result[i] = new DamageSubSystemVolumeOverride(part, sub, engIdx, center, half, v.ArmorMmRha, v.StructuralHp);
        }

        return result;
    }

    private static Vec3? ReadVector(double[]? values, AirframePartId part, string field)
    {
        if (values is null)
        {
            return null;
        }

        if (values.Length != 3 || !values.All(double.IsFinite))
        {
            throw new InvalidDataException($"damage.json: {part} {field} must be [x, y, z] in metres, body axes");
        }

        return new Vec3(values[0], values[1], values[2]);
    }

    private static void ApplyOverrides(List<DamagePartVolume> volumes, DamageVolumeOverride[]? overrides)
    {
        if (overrides is null)
        {
            return;
        }

        for (int k = 0; k < overrides.Length; k++)
        {
            DamageVolumeOverride ov = overrides[k];
            int index = volumes.FindLastIndex(v => v.PartId == ov.PartId);
            if (index < 0)
            {
                if (ov.PartId is AirframePartId.FuelTankMain or AirframePartId.FuelTankWingL or AirframePartId.FuelTankWingR)
                {
                    // Synthetic definitions (e.g. fuselage-only fuel clones) may omit tank zones listed in damage.json.
                    continue;
                }
                throw new InvalidDataException($"damage.json: this aircraft has no {ov.PartId}");
            }

            // The first row replaces the generic box. Each further row is one more piece of the same part, right behind
            // it, so the parts stay in their order.
            bool first = Array.FindIndex(overrides, o => o.PartId == ov.PartId) == k;
            if (!first && (ov.CenterBody is null || ov.HalfExtentsBody is null))
            {
                throw new InvalidDataException($"damage.json: a further {ov.PartId} volume needs center and halfExtents");
            }

            DamagePartVolume existing = volumes[index];
            DamagePartVolume measured = existing with
            {
                CenterBody = ov.CenterBody ?? existing.CenterBody,
                HalfExtentsBody = ov.HalfExtentsBody ?? existing.HalfExtentsBody,
                ArmorMmRha = ov.ArmorMmRha ?? existing.ArmorMmRha,
                StructuralHp = ov.StructuralHp ?? existing.StructuralHp,
                SelfSealing = ov.SelfSealing ?? existing.SelfSealing,
            };
            if (first)
            {
                volumes[index] = measured;
            }
            else
            {
                volumes.Insert(index + 1, measured);
            }
        }
    }
}

/// <summary>Parsed structural metadata and measured hit-volume overrides from <c>damage.json</c> (Specs 0157–0158).</summary>
public readonly record struct DamageProfileData(
    DamageVolumeOverride[] Volumes,
    StructuralArchetype? StructuralArchetype,
    bool? DavisWingOverride,
    int[]? CableRedundancy,
    ControlLinkageKind? ControlLinkageType,
    DamageSubSystemVolumeOverride[]? SubSystemVolumes = null);

/// <summary>One part of <c>damage.json</c>: only the given values replace the generic ones.</summary>
public readonly record struct DamageVolumeOverride(
    AirframePartId PartId,
    Vec3? CenterBody,
    Vec3? HalfExtentsBody,
    double? ArmorMmRha,
    double? StructuralHp,
    bool? SelfSealing);

/// <summary>One typed propulsion/fluid subsystem hitbox volume from <c>damage.json</c> (Spec 0158).</summary>
public readonly record struct DamageSubSystemVolumeOverride(
    AirframePartId PartId,
    DamageSubSystem SubSystem,
    int EngineIndex,
    Vec3 CenterBody,
    Vec3 HalfExtentsBody,
    double? ArmorMmRha,
    double? StructuralHp);

internal sealed class DamageOverrideDto
{
    public string? StructuralArchetype { get; init; }
    public bool? DavisWingOverride { get; init; }
    public int[]? CableRedundancy { get; init; }
    public string? ControlLinkageType { get; init; }
    public DamageVolumeOverrideDto[]? Volumes { get; init; }
    public DamageSubSystemVolumeDto[]? SubSystemVolumes { get; init; }
}

internal sealed class DamageVolumeOverrideDto
{
    public string? PartId { get; init; }
    public double[]? Center { get; init; }
    public double[]? HalfExtents { get; init; }
    public double? ArmorMmRha { get; init; }
    public double? StructuralHp { get; init; }
    public bool? SelfSealing { get; init; }
}

internal sealed class DamageSubSystemVolumeDto
{
    public string? PartId { get; init; }
    public string? SubSystem { get; init; }
    public int? EngineIndex { get; init; }
    public double[]? Center { get; init; }
    public double[]? HalfExtents { get; init; }
    public double? ArmorMmRha { get; init; }
    public double? StructuralHp { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(DamageOverrideDto))]
internal partial class DamageJsonContext : JsonSerializerContext
{
}
