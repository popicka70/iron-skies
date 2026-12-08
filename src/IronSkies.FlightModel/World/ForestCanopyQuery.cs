using System;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Deterministic forest-canopy height query surface (spec 0017 remaining work #2).
/// Returns the tree canopy top height above the local ground surface (metres) at
/// (<paramref name="eastMeters"/>, <paramref name="northMeters"/>), or 0.0 when
/// clear (no forest, clearing, airfield clear zone, water, or disabled).
/// </summary>
public interface IForestCanopyQuery
{
    double CanopyHeightAt(double eastMeters, double northMeters);
}

/// <summary>No forest canopy: default for tests, training, and <c>--no-forests</c>.</summary>
public sealed class NoForestCanopy : IForestCanopyQuery
{
    public static readonly NoForestCanopy Instance = new();

    public double CanopyHeightAt(double eastMeters, double northMeters) => 0.0;
}

/// <summary>
/// Pure-C# deterministic canopy height lookup from forest tile species weights
/// (matching <c>game/assets/forest/species.json</c>, <c>ForestStreamer</c> mean
/// scale 1.06, and wooded-swamp scale 0.65).
/// </summary>
public static class ForestCanopyHeights
{
    // Species canopy heights (m): 0=beech, 1=oak, 2=spruce, 3=pine, 4=fir, 5=birch.
    private static readonly double[] SpeciesHeightsMeters = { 28.0, 24.0, 33.0, 26.0, 34.0, 19.0 };

    /// <summary>Mean near/mid tree height scale matching ForestStreamer (0.88..1.24, mean 1.06).</summary>
    public const double MeanTreeScale = 1.06;

    /// <summary>Wooded swamp canopy scale matching <c>ForestSwampRules.ScaleFactor</c>.</summary>
    public const double SwampScale = 0.65;

    /// <summary>
    /// Computes the representative canopy top height above ground (metres) for a leaf
    /// class (0=broadleaf, 1=needle, 2=mixed, 3=fallback) from species weights.
    /// </summary>
    public static double ForLeafClass(int leaf, ReadOnlySpan<long> speciesWeights, bool isSwamp)
    {
        double weightedSum = 0.0;
        long total = 0;
        int count = System.Math.Min(speciesWeights.Length, SpeciesHeightsMeters.Length);
        for (int i = 0; i < count; i++)
        {
            long weight = speciesWeights[i];
            if (weight > 0)
            {
                weightedSum += SpeciesHeightsMeters[i] * weight;
                total += weight;
            }
        }

        return FinalizeHeight(leaf, weightedSum, total, isSwamp);
    }

    /// <summary>
    /// Allocation-free overload reading directly from a tile's 2D <c>[3, SpeciesCount]</c>
    /// weight table.
    /// </summary>
    public static double ForLeafClass(int leaf, long[,] leafWeights, int speciesCount, bool isSwamp)
    {
        double weightedSum = 0.0;
        long total = 0;
        if ((uint)leaf < (uint)leafWeights.GetLength(0))
        {
            int count = System.Math.Min(System.Math.Min(speciesCount, leafWeights.GetLength(1)),
                SpeciesHeightsMeters.Length);
            for (int i = 0; i < count; i++)
            {
                long weight = leafWeights[leaf, i];
                if (weight > 0)
                {
                    weightedSum += SpeciesHeightsMeters[i] * weight;
                    total += weight;
                }
            }
        }

        return FinalizeHeight(leaf, weightedSum, total, isSwamp);
    }

    private static double FinalizeHeight(int leaf, double weightedSum, long total, bool isSwamp)
    {
        double mean = total > 0
            ? weightedSum / total
            : leaf switch
            {
                1 => 30.8, // conifer fallback (spruce/pine/fir)
                2 => 27.5, // mixed fallback
                _ => 25.0, // broadleaf fallback (beech/oak/birch)
            };

        double height = mean * MeanTreeScale;
        if (isSwamp)
        {
            height *= SwampScale;
        }

        return height;
    }
}
