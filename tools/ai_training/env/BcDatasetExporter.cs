using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Exports deterministic <see cref="PursuitPilot"/> or <see cref="LeadPursuitTeacher"/>
/// rollouts across all 5 scenarios into compact <c>ISBC</c> v1 binary datasets for
/// behavioral-cloning warm starts (Spec 0036 Steps 4 &amp; 6).
/// </summary>
internal static class BcDatasetExporter
{
    private const uint MagicI32 = 0x43425349; // "ISBC" little-endian

    public static int Export(
        TrainingConfig config,
        string outPath,
        int episodes,
        int maxStepsPerEpisode,
        string teacherKind = "lead",
        string? daggerPolicyPath = null)
    {
        AircraftDefinition[] agentPool = BatchRunner.LoadAircraftPool(config.AssetsRoot, config.AircraftPool, config.AircraftId);
        AircraftDefinition[] oppPool = BatchRunner.LoadAircraftPool(config.AssetsRoot, config.OpponentPool, config.OpponentId);
        PolicyNetwork[]? oppPolicies = BatchRunner.LoadPolicyPool(config.OpponentPolicyPaths);
        PolicyNetwork? daggerNet = !string.IsNullOrWhiteSpace(daggerPolicyPath)
            ? PolicyNetwork.Load(daggerPolicyPath)
            : null;
        AmmunitionCatalogue ammo = AmmunitionLoader.LoadFromDirectory(
            Path.Combine(config.AssetsRoot, "weapons"));

        var envConfig = new TrainingConfig
        {
            NumEnvs = 1,
            Threads = 1,
            MaxDecisionSteps = maxStepsPerEpisode,
            AircraftId = config.AircraftId,
            OpponentId = config.OpponentId,
            AircraftPool = config.AircraftPool,
            OpponentPool = config.OpponentPool,
            DefaultScenario = config.DefaultScenario,
            RewardProfile = config.RewardProfile,
            OpponentPerceives = config.OpponentPerceives,
            OpponentPolicyPaths = config.OpponentPolicyPaths,
            OpponentPolicyProb = config.OpponentPolicyProb,
            AssetsRoot = config.AssetsRoot,
        };

        var slot = new EnvSlot(agentPool, oppPool, ammo, envConfig, oppPolicies);
        var obs = new float[TrainingConfig.ObsDim];
        var nextObs = new float[TrainingConfig.ObsDim];
        var teacherAct = new float[TrainingConfig.ActDim];
        var rolloutAct = new float[TrainingConfig.ActDim];
        double[]? obsD = daggerNet is not null ? new double[daggerNet.ObsDim] : null;
        double[]? actD = daggerNet is not null ? new double[daggerNet.ActDim] : null;
        double[]? scratchA = daggerNet is not null ? new double[daggerNet.MaxLayerWidth] : null;
        double[]? scratchB = daggerNet is not null ? new double[daggerNet.MaxLayerWidth] : null;

        var allObs = new List<float>(episodes * maxStepsPerEpisode * TrainingConfig.ObsDim);
        var allAct = new List<float>(episodes * maxStepsPerEpisode * TrainingConfig.ActDim);
        bool useLead = !string.Equals(teacherKind, "pursuit", StringComparison.OrdinalIgnoreCase);

        int count = 0;
        for (int ep = 0; ep < episodes; ep++)
        {
            ulong seed = 0x0036_BC00UL + (ulong)ep + (daggerNet is not null ? 0x00D4_0000UL : 0UL);
            var scenario = (TrainingScenario)(ep % TrainingConfig.ScenarioCount);
            slot.Reset(seed, scenario, obs);
            LeadPursuitTeacher? leadTeacher = useLead ? new LeadPursuitTeacher(config.RewardProfile) : null;
            PursuitPilot? pursuitTeacher = useLead
                ? null
                : new PursuitPilot(new PilotPerception(
                    PerceptionProfile.Average.ApplyCanopy(slot.AgentSim.Definition.Perception),
                    seed: seed ^ 0x3333_0036UL));

            for (int step = 0; step < maxStepsPerEpisode; step++)
            {
                if (leadTeacher is not null)
                {
                    slot.ComputeTeacherAction(leadTeacher, teacherAct);
                }
                else
                {
                    slot.ComputeTeacherAction(pursuitTeacher!, teacherAct);
                }

                for (int i = 0; i < TrainingConfig.ObsDim; i++)
                {
                    allObs.Add(obs[i]);
                }

                for (int i = 0; i < TrainingConfig.ActDim; i++)
                {
                    allAct.Add(teacherAct[i]);
                }

                count++;
                if (daggerNet is not null)
                {
                    for (int i = 0; i < TrainingConfig.ObsDim; i++)
                    {
                        obsD![i] = obs[i];
                    }

                    daggerNet.Evaluate(obsD!, actD!, scratchA!, scratchB!);
                    for (int i = 0; i < TrainingConfig.ActDim; i++)
                    {
                        rolloutAct[i] = (float)actD![i];
                    }

                    slot.Step(rolloutAct, nextObs, out _, out byte term, out byte trunc, out _);
                    if (term != 0 || trunc != 0)
                    {
                        break;
                    }
                }
                else
                {
                    slot.Step(teacherAct, nextObs, out _, out byte term, out byte trunc, out _);
                    if (term != 0 || trunc != 0)
                    {
                        break;
                    }
                }

                Array.Copy(nextObs, obs, TrainingConfig.ObsDim);
            }
        }

        WriteIsbc(outPath, count, allObs, allAct);
        string modeLabel = daggerNet is not null ? $"{teacherKind}+dagger" : teacherKind;
        Console.WriteLine(
            $"Exported BC dataset ({modeLabel}): episodes={episodes} samples={count} path={outPath}");
        return 0;
    }

    internal static void WriteIsbc(string outPath, int sampleCount, IReadOnlyList<float> allObs, IReadOnlyList<float> allAct)
    {
        string? dir = Path.GetDirectoryName(Path.GetFullPath(outPath));
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        using var fs = new FileStream(outPath, FileMode.Create, FileAccess.Write, FileShare.None);
        using var bw = new BinaryWriter(fs);
        bw.Write(MagicI32);
        bw.Write((uint)sampleCount);
        bw.Write((uint)TrainingConfig.ObsDim);
        bw.Write((uint)TrainingConfig.ActDim);

        for (int i = 0; i < allObs.Count; i++)
        {
            bw.Write(allObs[i]);
        }

        for (int i = 0; i < allAct.Count; i++)
        {
            bw.Write(allAct[i]);
        }
    }
}
