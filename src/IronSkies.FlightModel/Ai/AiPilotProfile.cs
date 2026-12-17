using IronSkies.FlightModel.Aircraft;

namespace IronSkies.FlightModel.Ai;

/// <summary>Tactical flying style of a learned AI fighter pilot (Spec 0036 Step 6).</summary>
public enum AiPilotPersonality : byte
{
    Balanced = 0,
    TurnFighter = 1,
    BoomAndZoom = 2,
    SurvivalFirst = 3,
}

/// <summary>Pilot proficiency tier combining perception acuity and motor-noise sigma (Spec 0036 Step 6).</summary>
public enum AiSkillTier : byte
{
    Novice = 0,
    Average = 1,
    Veteran = 2,
}

/// <summary>
/// Bundles a learned pilot's personality policy selection, skill-tier <see cref="PerceptionProfile"/>,
/// deterministic control-noise scale, and policy evaluation cadence (Spec 0036 Step 6).
/// </summary>
public readonly record struct AiPilotProfile(
    AiPilotPersonality Personality,
    AiSkillTier SkillTier,
    PerceptionProfile Perception,
    double ActionNoiseSigma,
    int DecisionIntervalTicks)
{
    /// <summary>30 Hz decision cadence at the 240 Hz simulation timestep.</summary>
    public const int DefaultDecisionIntervalTicks = 8;

    /// <summary>Creates a validated <see cref="AiPilotProfile"/> for a personality, skill tier, and optional canopy.</summary>
    public static AiPilotProfile Create(
        AiPilotPersonality personality,
        AiSkillTier skillTier,
        CanopyVisibility? canopy = null)
    {
        PerceptionProfile basePerception = skillTier switch
        {
            AiSkillTier.Novice => PerceptionProfile.Novice,
            AiSkillTier.Veteran => PerceptionProfile.Veteran,
            _ => PerceptionProfile.Average,
        };

        double noiseSigma = skillTier switch
        {
            AiSkillTier.Novice => 0.06,
            AiSkillTier.Veteran => 0.0,
            _ => 0.025,
        };

        return new AiPilotProfile(
            Personality: personality,
            SkillTier: skillTier,
            Perception: basePerception.ApplyCanopy(canopy),
            ActionNoiseSigma: noiseSigma,
            DecisionIntervalTicks: DefaultDecisionIntervalTicks);
    }

    /// <summary>Returns the canonical policy filename under <c>assets/ai/policies/</c>.</summary>
    public static string DefaultPolicyFileName(AiPilotPersonality personality) => personality switch
    {
        AiPilotPersonality.TurnFighter => "fighter_turn.ispn",
        AiPilotPersonality.BoomAndZoom => "fighter_bnz.ispn",
        AiPilotPersonality.SurvivalFirst => "fighter_survivor.ispn",
        _ => "fighter_v1.ispn",
    };
}
