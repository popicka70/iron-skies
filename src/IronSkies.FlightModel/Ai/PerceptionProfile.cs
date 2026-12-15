using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Ai;

/// <summary>
/// Tunable human limits of one AI pilot's senses (spec 0036 step 2). Angles in radians,
/// distances in metres, times in seconds. Presets model skill; per-aircraft canopy
/// visibility (bubble vs. framed hood) is a later data item.
/// </summary>
/// <param name="ReactionSeconds">Delay between what happens and what the pilot acts on.</param>
/// <param name="RearBlindHalfAngleRad">Cone straight behind hidden by tail, armour and headrest.</param>
/// <param name="DownwardLimitForwardRad">How far below the body horizontal the pilot sees ahead (nose blocks).</param>
/// <param name="DownwardLimitSideRad">How far below the body horizontal the pilot sees abeam (over the side).</param>
/// <param name="CertainDetectionRangeM">Inside this range a visible target is spotted at <paramref name="DetectionRatePerSecond"/>.</param>
/// <param name="MaxDetectionRangeM">Beyond this range a target cannot be spotted (it can still be tracked once spotted).</param>
/// <param name="MaxTrackingRangeM">Beyond this range a tracked target is lost from sight.</param>
/// <param name="DetectionRatePerSecond">Spotting hazard rate inside <paramref name="CertainDetectionRangeM"/>; falls with range squared beyond it.</param>
/// <param name="RearHemisphereDetectionScale">Spotting-rate multiplier behind the wing line (pilots search ahead more).</param>
/// <param name="ReacquireDetectionScale">Spotting-rate multiplier while the pilot still remembers where the target went.</param>
/// <param name="MemorySeconds">How long an unseen target is dead-reckoned before it is forgotten.</param>
/// <param name="SunGlareHalfAngleRad">A target this close to the sun cannot be seen.</param>
/// <param name="AngularNoiseRad">1-σ bearing/elevation estimation error (slowly varying).</param>
/// <param name="RangeNoiseFraction">1-σ relative range estimation error (slowly varying).</param>
/// <param name="VelocityNoiseFraction">1-σ relative-velocity estimation error as a fraction of closure speed.</param>
/// <param name="NoiseCorrelationSeconds">Time constant of the estimation errors (they wander, not jitter).</param>
/// <param name="GToleranceOffsetG">Added to the G thresholds of <see cref="PilotGPhysiology"/> (fitness, straining manoeuvre).</param>
public sealed record PerceptionProfile(
    double ReactionSeconds = 0.25,
    double RearBlindHalfAngleRad = 20.0 * DeterministicMath.DegToRad,
    double DownwardLimitForwardRad = 10.0 * DeterministicMath.DegToRad,
    double DownwardLimitSideRad = 30.0 * DeterministicMath.DegToRad,
    double CertainDetectionRangeM = 800.0,
    double MaxDetectionRangeM = 6_000.0,
    double MaxTrackingRangeM = 8_000.0,
    double DetectionRatePerSecond = 1.5,
    double RearHemisphereDetectionScale = 0.5,
    double ReacquireDetectionScale = 4.0,
    double MemorySeconds = 10.0,
    double SunGlareHalfAngleRad = 8.0 * DeterministicMath.DegToRad,
    double AngularNoiseRad = 0.6 * DeterministicMath.DegToRad,
    double RangeNoiseFraction = 0.12,
    double VelocityNoiseFraction = 0.10,
    double NoiseCorrelationSeconds = 1.5,
    double GToleranceOffsetG = 0.0)
{
    /// <summary>Upper bound for <see cref="ReactionSeconds"/>; sizes the delay buffer.</summary>
    public const double MaxReactionSeconds = 1.0;

    /// <summary>Average squadron pilot.</summary>
    public static PerceptionProfile Average { get; } = new();

    /// <summary>Fresh pilot: slow, poor lookout, bad range estimation, low G tolerance.</summary>
    public static PerceptionProfile Novice { get; } = new(
        ReactionSeconds: 0.40,
        RearBlindHalfAngleRad: 30.0 * DeterministicMath.DegToRad,
        CertainDetectionRangeM: 500.0,
        MaxDetectionRangeM: 4_000.0,
        DetectionRatePerSecond: 0.8,
        RearHemisphereDetectionScale: 0.25,
        MemorySeconds: 6.0,
        AngularNoiseRad: 1.2 * DeterministicMath.DegToRad,
        RangeNoiseFraction: 0.25,
        VelocityNoiseFraction: 0.20,
        GToleranceOffsetG: -0.5);

    /// <summary>Experienced ace: quick, checks six, judges range well, strains against G.</summary>
    public static PerceptionProfile Veteran { get; } = new(
        ReactionSeconds: 0.18,
        RearBlindHalfAngleRad: 15.0 * DeterministicMath.DegToRad,
        CertainDetectionRangeM: 1_200.0,
        MaxDetectionRangeM: 8_000.0,
        MaxTrackingRangeM: 10_000.0,
        DetectionRatePerSecond: 2.5,
        RearHemisphereDetectionScale: 0.8,
        MemorySeconds: 15.0,
        AngularNoiseRad: 0.3 * DeterministicMath.DegToRad,
        RangeNoiseFraction: 0.06,
        VelocityNoiseFraction: 0.05,
        GToleranceOffsetG: 0.5);

    /// <summary>Returns a validated copy with per-aircraft canopy visibility overrides applied.</summary>
    public PerceptionProfile ApplyCanopy(CanopyVisibility? canopy)
    {
        if (canopy is null)
        {
            return this;
        }

        PerceptionProfile updated = this with
        {
            RearBlindHalfAngleRad = canopy.RearBlindHalfAngleDeg is { } rear
                ? rear * DeterministicMath.DegToRad
                : RearBlindHalfAngleRad,
            DownwardLimitForwardRad = canopy.DownwardLimitForwardDeg is { } fwd
                ? fwd * DeterministicMath.DegToRad
                : DownwardLimitForwardRad,
            DownwardLimitSideRad = canopy.DownwardLimitSideDeg is { } side
                ? side * DeterministicMath.DegToRad
                : DownwardLimitSideRad,
        };
        updated.Validate();
        return updated;
    }

    /// <summary>Throws when a value is outside its physical range.</summary>
    public void Validate()
    {
        Require(ReactionSeconds >= 0.0 && ReactionSeconds <= MaxReactionSeconds, nameof(ReactionSeconds));
        Require(RearBlindHalfAngleRad >= 0.0 && RearBlindHalfAngleRad < DeterministicMath.Pi / 2.0,
            nameof(RearBlindHalfAngleRad));
        Require(DownwardLimitForwardRad >= 0.0 && DownwardLimitForwardRad <= DeterministicMath.Pi / 2.0,
            nameof(DownwardLimitForwardRad));
        Require(DownwardLimitSideRad >= 0.0 && DownwardLimitSideRad <= DeterministicMath.Pi / 2.0,
            nameof(DownwardLimitSideRad));
        Require(CertainDetectionRangeM > 0.0, nameof(CertainDetectionRangeM));
        Require(MaxDetectionRangeM >= CertainDetectionRangeM, nameof(MaxDetectionRangeM));
        Require(MaxTrackingRangeM >= MaxDetectionRangeM, nameof(MaxTrackingRangeM));
        Require(DetectionRatePerSecond > 0.0, nameof(DetectionRatePerSecond));
        Require(RearHemisphereDetectionScale >= 0.0, nameof(RearHemisphereDetectionScale));
        Require(ReacquireDetectionScale >= 1.0, nameof(ReacquireDetectionScale));
        Require(MemorySeconds >= 0.0, nameof(MemorySeconds));
        Require(SunGlareHalfAngleRad >= 0.0 && SunGlareHalfAngleRad < DeterministicMath.Pi / 4.0,
            nameof(SunGlareHalfAngleRad));
        Require(AngularNoiseRad >= 0.0 && AngularNoiseRad < 0.2, nameof(AngularNoiseRad));
        Require(RangeNoiseFraction >= 0.0 && RangeNoiseFraction < 0.5, nameof(RangeNoiseFraction));
        Require(VelocityNoiseFraction >= 0.0 && VelocityNoiseFraction < 0.5, nameof(VelocityNoiseFraction));
        Require(NoiseCorrelationSeconds > 0.0, nameof(NoiseCorrelationSeconds));
        Require(GToleranceOffsetG >= -2.0 && GToleranceOffsetG <= 2.0, nameof(GToleranceOffsetG));
    }

    private static void Require(bool ok, string name)
    {
        if (!ok)
        {
            throw new ArgumentOutOfRangeException(name, "Perception profile value out of range.");
        }
    }
}
