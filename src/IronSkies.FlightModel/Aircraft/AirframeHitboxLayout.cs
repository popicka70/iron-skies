using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>One body-frame oriented box hitbox volume belonging to a canonical airframe part.</summary>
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
    double StabilityShare);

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
    /// One entry per part at its generic station: where the mass of a lost part is taken from. <c>damage.json</c> only
    /// says where a round hits, so it cannot change the flight of the aircraft.
    /// </summary>
    public DamagePartVolume[] MassParts { get; }

    public double BoundingRadiusM { get; }

    public AirframeHitboxLayout(DamagePartVolume[] volumes, double boundingRadiusM, DamagePartVolume[]? massParts = null)
    {
        Volumes = volumes;
        BoundingRadiusM = boundingRadiusM;
        MassParts = massParts ?? volumes;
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

        // Engines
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

        // Fuel tanks (self-sealing for 1943+ frontline combat types)
        bool selfSealing = d.EmptyMassKg > 2000.0 && !string.Equals(d.Id, "ju52-3m", StringComparison.Ordinal);
        list.Add(new DamagePartVolume(AirframePartId.FuelTankMain,
            new Vec3(0.30, 0.0, 0.05), new Vec3(0.70, fuseRadius * 0.65, 0.35),
            1.5, 45.0 * hpScale, IsSpar: false, SelfSealing: selfSealing, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.FuelTankWingL,
            new Vec3(0.15, -innerMidY, 0.05), new Vec3(0.45, innerHalfY * 0.65, wingThick * 0.8),
            1.2, 40.0 * hpScale, IsSpar: false, SelfSealing: selfSealing, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));
        list.Add(new DamagePartVolume(AirframePartId.FuelTankWingR,
            new Vec3(0.15, innerMidY, 0.05), new Vec3(0.45, innerHalfY * 0.65, wingThick * 0.8),
            1.2, 40.0 * hpScale, IsSpar: false, SelfSealing: selfSealing, MassFraction: 0.0, LiftShare: 0.0, StabilityShare: 0.0));

        DamagePartVolume[] massParts = list.ToArray();
        ApplyOverrides(list, d.DamageVolumes);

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

        return new AirframeHitboxLayout(list.ToArray(), DeterministicMath.Sqrt(maxRadiusSq) + 0.5, massParts);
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

        if (dto.Volumes is not { Length: > 0 })
        {
            return new DamageProfileData([], archetype, dto.DavisWingOverride, redundancy, linkageKind);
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

        return new DamageProfileData(result, archetype, dto.DavisWingOverride, redundancy, linkageKind);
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

/// <summary>Parsed structural metadata and measured hit-volume overrides from <c>damage.json</c> (Spec 0157).</summary>
public readonly record struct DamageProfileData(
    DamageVolumeOverride[] Volumes,
    StructuralArchetype? StructuralArchetype,
    bool? DavisWingOverride,
    int[]? CableRedundancy,
    ControlLinkageKind? ControlLinkageType);

/// <summary>One part of <c>damage.json</c>: only the given values replace the generic ones.</summary>
public readonly record struct DamageVolumeOverride(
    AirframePartId PartId,
    Vec3? CenterBody,
    Vec3? HalfExtentsBody,
    double? ArmorMmRha,
    double? StructuralHp,
    bool? SelfSealing);

internal sealed class DamageOverrideDto
{
    public string? StructuralArchetype { get; init; }
    public bool? DavisWingOverride { get; init; }
    public int[]? CableRedundancy { get; init; }
    public string? ControlLinkageType { get; init; }
    public DamageVolumeOverrideDto[]? Volumes { get; init; }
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

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(DamageOverrideDto))]
internal partial class DamageJsonContext : JsonSerializerContext
{
}
