using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

public sealed partial class WorldDestructionState
{
    /// <summary>
    /// Scoped ignition probability multiplier applied while resolving a specific detonation
    /// (spec 0057 Layer 6b). Defaults to <c>1.0</c> so legacy 3-argument callers remain bit-identical.
    /// </summary>
    public double ActiveFireChanceMultiplier { get; set; } = 1.0;

    /// <summary>
    /// Scoped kindling delay (seconds) recorded for presentation-layer blast-snuff ramp.
    /// </summary>
    public double ActiveKindleDelaySeconds { get; set; } = 6.0;

    private bool EvaluateFireIgnition(ulong id, uint tick, DamageStage stage, double baseFireChance)
    {
        double mult = ActiveFireChanceMultiplier;
        if (!double.IsFinite(mult)) mult = 1.0;
        double effectiveChance = DeterministicMath.Clamp(baseFireChance * mult, 0.0, 1.0);
        if (effectiveChance <= 0.0) return false;
        if (effectiveChance >= 1.0) return true;
        ulong seed = id ^ ((ulong)tick * 0x9E37_79B9_7F4A_7C15UL) ^ ((ulong)stage << 56);
        double roll = (SplitMix64(seed) >> 11) * (1.0 / (1UL << 53));
        return roll < effectiveChance;
    }

    /// <summary>Computes smooth [0..1] kindling ramp from blast snuff to full active fire.</summary>
    public static double ComputeKindlingRamp(double elapsedSec, double kindleDelaySec)
    {
        if (elapsedSec <= 0.0) return 0.0;
        if (kindleDelaySec <= 0.01) return 1.0;
        double t = DeterministicMath.Clamp(elapsedSec / kindleDelaySec, 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
