using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Aircraft;

/// <summary>
/// Material and structural load curves for the 7 WW2 airframe archetypes (ADR-0068 Pillar 2, Spec 0157).
/// Deterministic, zero-allocation, <see cref="DeterministicMath"/> only.
/// </summary>
public static class StructuralArchetypeCurves
{
    /// <summary>
    /// Residual wing bending strength factor <c>k_arch(I)</c> for panel integrity <paramref name="integrity"/> in [0, 1].
    /// Supports the historical B-24J high-aspect-ratio Davis wing override (<c>0.35 + 0.65 * I^1.15</c>).
    /// </summary>
    public static double ResidualBendingFactor(
        StructuralArchetype archetype, double integrity, bool davisWingOverride = false)
    {
        double i = DeterministicMath.Clamp(integrity, 0.0, 1.0);
        if (i >= 1.0)
        {
            return 1.0;
        }

        if (davisWingOverride)
        {
            return 0.35 + 0.65 * (i > 0.0 ? DeterministicMath.Pow(i, 1.15) : 0.0);
        }

        return archetype switch
        {
            StructuralArchetype.SingleSparMetal => 0.25 + 0.75 * (i > 0.0 ? DeterministicMath.Pow(i, 1.35) : 0.0),
            StructuralArchetype.MultiSparMetal => 0.45 + 0.55 * (i > 0.0 ? DeterministicMath.Pow(i, 0.85) : 0.0),
            StructuralArchetype.HeavyTrussBomber => 0.50 + 0.50 * (i > 0.0 ? DeterministicMath.Pow(i, 0.80) : 0.0),
            StructuralArchetype.GeodeticFabric => 0.60 + 0.40 * (i > 0.0 ? DeterministicMath.Pow(i, 0.70) : 0.0),
            StructuralArchetype.WoodMonocoque => 0.38 + 0.62 * i,
            StructuralArchetype.LightAlloy => 0.20 + 0.80 * (i > 0.0 ? DeterministicMath.Pow(i, 1.40) : 0.0),
            StructuralArchetype.EarlyJet => 0.42 + 0.58 * (i > 0.0 ? DeterministicMath.Pow(i, 0.95) : 0.0),
            _ => 0.25 + 0.75 * (i > 0.0 ? DeterministicMath.Pow(i, 1.35) : 0.0),
        };
    }

    /// <summary>Residual torsional stiffness factor <c>k_GJ(I)</c> for panel integrity <paramref name="integrity"/> in [0, 1].</summary>
    public static double TorsionalStiffnessFactor(StructuralArchetype archetype, double integrity)
    {
        double i = DeterministicMath.Clamp(integrity, 0.0, 1.0);
        if (i >= 1.0)
        {
            return 1.0;
        }

        return archetype switch
        {
            StructuralArchetype.SingleSparMetal => 0.35 + 0.65 * i,
            StructuralArchetype.MultiSparMetal => 0.45 + 0.55 * i,
            StructuralArchetype.HeavyTrussBomber => 0.50 + 0.50 * i,
            StructuralArchetype.GeodeticFabric => 0.55 + 0.45 * i,
            StructuralArchetype.WoodMonocoque => 0.40 + 0.60 * i,
            StructuralArchetype.LightAlloy => 0.30 + 0.70 * i,
            StructuralArchetype.EarlyJet => 0.45 + 0.55 * i,
            _ => 0.35 + 0.65 * i,
        };
    }

    /// <summary>Low-cycle crack-growth fatigue rate multiplier <c>c_fat</c> for <paramref name="archetype"/>.</summary>
    public static double FatigueRateMultiplier(StructuralArchetype archetype) => archetype switch
    {
        StructuralArchetype.SingleSparMetal => 1.00,
        StructuralArchetype.MultiSparMetal => 0.70,
        StructuralArchetype.HeavyTrussBomber => 0.65,
        StructuralArchetype.GeodeticFabric => 0.55,
        StructuralArchetype.WoodMonocoque => 0.35,
        StructuralArchetype.LightAlloy => 1.15,
        StructuralArchetype.EarlyJet => 0.85,
        _ => 1.00,
    };

    /// <summary>Parses a JSON structural archetype token; throws on an invalid non-empty name.</summary>
    public static StructuralArchetype ParseArchetype(string? token)
    {
        if (string.IsNullOrWhiteSpace(token))
        {
            return StructuralArchetype.SingleSparMetal;
        }

        if (Enum.TryParse(token.Trim(), ignoreCase: true, out StructuralArchetype parsed)
            && Enum.IsDefined(parsed))
        {
            return parsed;
        }

        throw new InvalidDataException($"Unknown structuralArchetype '{token}'.");
    }

    /// <summary>Parses a JSON control linkage construction token; defaults to <see cref="ControlLinkageKind.Cable"/>.</summary>
    public static ControlLinkageKind ParseLinkageKind(string? token)
    {
        if (string.IsNullOrWhiteSpace(token))
        {
            return ControlLinkageKind.Cable;
        }

        return token.Trim().ToLowerInvariant() switch
        {
            "cable" => ControlLinkageKind.Cable,
            "pushrod" => ControlLinkageKind.Pushrod,
            "mixed" => ControlLinkageKind.Mixed,
            _ => throw new InvalidDataException($"Unknown controlLinkageType '{token}'."),
        };
    }
}
