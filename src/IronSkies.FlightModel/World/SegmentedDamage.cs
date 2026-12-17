using System;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Progressive damage stages for an individual span, pier bay, or dam section (spec 0040).
/// </summary>
public enum SectionStage : byte
{
    Intact = 0,
    Damaged = 1,
    Collapsed = 2,
}

/// <summary>
/// Structural family for multi-section bridges and dams.
/// </summary>
public enum SegmentedKind : byte
{
    Bridge = 0,
    DamGravity = 1,
    DamArch = 2,
    DamEarth = 3,
}

/// <summary>
/// Wire-safe and renderer-safe value snapshot of a single segmented bridge or dam.
/// Packs up to 8 section stages (2 bits/section), 9 pier collapse bits, and breach/flood timers.
/// </summary>
public readonly record struct SegmentedStructureSnapshot
{
    public readonly ulong CanonicalId;
    public readonly SegmentedKind Kind;
    public readonly byte SectionCount;
    public readonly ushort StageBits;
    public readonly ushort PierCollapsedMask;
    public readonly byte FireMask;
    public readonly uint Revision;
    public readonly float BreachFraction;
    public readonly float FloodAgeSeconds;
    public readonly float ReservoirDrawdownMeters;

    public SegmentedStructureSnapshot(
        ulong canonicalId,
        SegmentedKind kind,
        byte sectionCount,
        ushort stageBits,
        ushort pierCollapsedMask,
        byte fireMask,
        uint revision,
        float breachFraction,
        float floodAgeSeconds,
        float reservoirDrawdownMeters)
    {
        CanonicalId = canonicalId;
        Kind = kind;
        SectionCount = (byte)System.Math.Clamp((int)sectionCount, 1, BridgeGeometry.MaxSections);
        StageBits = stageBits;
        PierCollapsedMask = pierCollapsedMask;
        FireMask = fireMask;
        Revision = revision;
        BreachFraction = breachFraction;
        FloodAgeSeconds = floodAgeSeconds;
        ReservoirDrawdownMeters = reservoirDrawdownMeters;
    }

    public bool IsDam => Kind != SegmentedKind.Bridge;

    public SectionStage StageAt(int sectionIndex)
    {
        if ((uint)sectionIndex >= SectionCount)
        {
            return SectionStage.Intact;
        }

        int raw = (StageBits >> (sectionIndex * 2)) & 0b11;
        return raw >= (int)SectionStage.Collapsed ? SectionStage.Collapsed : (SectionStage)raw;
    }

    public bool IsPierCollapsed(int pierIndex)
    {
        if ((uint)pierIndex > (uint)SectionCount)
        {
            return false;
        }

        return (PierCollapsedMask & (1 << pierIndex)) != 0;
    }

    public bool IsSectionBurning(int sectionIndex)
    {
        if ((uint)sectionIndex >= SectionCount)
        {
            return false;
        }

        return (FireMask & (1 << sectionIndex)) != 0;
    }

    public bool HasAnyCollapsedSection
    {
        get
        {
            for (int i = 0; i < SectionCount; i++)
            {
                if (StageAt(i) == SectionStage.Collapsed)
                {
                    return true;
                }
            }

            return false;
        }
    }
}

/// <summary>
/// Compact runtime record of an active breached dam driving downstream flood evaluation.
/// </summary>
public readonly record struct ActiveDamFlood(
    ulong CanonicalId,
    float BreachFraction,
    float FloodAgeSeconds,
    float ReservoirDrawdownMeters);

/// <summary>
/// Read-only, zero-allocation query surface for segmented bridge/dam destruction state.
/// </summary>
public interface ISegmentedDamageReader
{
    uint SegmentedRevision { get; }

    bool TryGetSegmentedState(ulong canonicalId, out SegmentedStructureSnapshot snapshot);

    SectionStage GetSectionStage(ulong canonicalId, int sectionIndex);

    bool IsPierCollapsed(ulong canonicalId, int pierIndex);

    bool IsDamBreached(
        ulong canonicalId,
        out double breachFraction,
        out double floodAgeSeconds,
        out double reservoirDrawdownMeters);

    void CopyActiveDamFloods(Span<ActiveDamFlood> destination, out int count);
}

/// <summary>
/// Tunable parameters for progressive multi-section bridge/dam destruction and flood collapse,
/// matching the <c>bridgesAndDams</c> section in <c>game/assets/structures/destruction.json</c>.
/// </summary>
public sealed class SegmentedDestructionConfig
{
    public int BridgeLightHp { get; init; } = 600;
    public int BridgeSteelHp { get; init; } = 1800;
    public int BridgeMasonryHp { get; init; } = 2600;
    public int BridgePierHp { get; init; } = 1600;
    public int DamGravityBayHp { get; init; } = 7500;
    public int DamArchBayHp { get; init; } = 5000;
    public int DamEarthBayHp { get; init; } = 11000;
    public double DamagedThresholdPercent { get; init; } = 65.0;
    public double ArchDamFlankCascadeRatio { get; init; } = 0.40;
    public double HydrostaticDepthFactorPerMeter { get; init; } = 0.033;
    public double HydrostaticMaxBoost { get; init; } = 1.825;
    public double MinBlastDamage { get; init; } = 50.0;
    public double FloodDestroyMinDepthM { get; init; } = 2.0;
    public double FloodDestroyMinSpeedMps { get; init; } = 4.0;
    public double FloodDamagePerSecond { get; init; } = 850.0;
    public double DamBreachErosionDamagePerSecond { get; init; } = 850.0;

    public static SegmentedDestructionConfig Default { get; } = new();

    public ushort DefaultSectionMaxHp(SegmentedKind kind, StructureCell.Bridge bridgeType) => kind switch
    {
        SegmentedKind.DamArch => ClampHp(DamArchBayHp),
        SegmentedKind.DamEarth => ClampHp(DamEarthBayHp),
        SegmentedKind.DamGravity => ClampHp(DamGravityBayHp),
        _ => bridgeType switch
        {
            StructureCell.Bridge.StoneArch or StructureCell.Bridge.Viaduct => ClampHp(BridgeMasonryHp),
            StructureCell.Bridge.Truss or StructureCell.Bridge.Girder or StructureCell.Bridge.Bascule => ClampHp(BridgeSteelHp),
            _ => ClampHp(BridgeLightHp),
        },
    };

    public double ComputeHydrostaticAmplification(double submergenceDepthMeters)
    {
        if (submergenceDepthMeters <= 0.0)
        {
            return 1.0;
        }

        double boost = 1.0 + submergenceDepthMeters * HydrostaticDepthFactorPerMeter;
        return boost > HydrostaticMaxBoost ? HydrostaticMaxBoost : boost;
    }

    private static ushort ClampHp(int value) =>
        (ushort)System.Math.Clamp(value, 1, ushort.MaxValue);
}
