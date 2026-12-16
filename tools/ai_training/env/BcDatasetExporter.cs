using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Exports deterministic <see cref="PursuitPilot"/> expert rollouts across all 5 scenarios
/// into compact <c>ISBC</c> v1 binary datasets for behavioral-cloning warm starts (Spec 0036 Step 4).
/// </summary>
internal static class BcDatasetExporter
{
    private const uint MagicI32 = 0x43425349; // "ISBC" little-endian

    public static int Export(TrainingConfig config, string outPath, int episodes, int maxStepsPerEpisode)
    {
        string aircraftRoot = Path.Combine(config.AssetsRoot, "aircraft");
        AircraftDefinition agentDef = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, config.AircraftId));
        AircraftDefinition oppDef = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, config.OpponentId));
        AmmunitionCatalogue ammo = AmmunitionLoader.LoadFromDirectory(
            Path.Combine(config.AssetsRoot, "weapons"));

        var envConfig = new TrainingConfig
        {
            NumEnvs = 1,
            Threads = 1,
            MaxDecisionSteps = maxStepsPerEpisode,
            AircraftId = config.AircraftId,
            OpponentId = config.OpponentId,
            DefaultScenario = config.DefaultScenario,
            OpponentPerceives = config.OpponentPerceives,
            AssetsRoot = config.AssetsRoot,
        };

        var slot = new EnvSlot(agentDef, oppDef, ammo, envConfig);
        var obs = new float[TrainingConfig.ObsDim];
        var nextObs = new float[TrainingConfig.ObsDim];
        var act = new float[TrainingConfig.ActDim];

        var allObs = new List<float>(episodes * maxStepsPerEpisode * TrainingConfig.ObsDim);
        var allAct = new List<float>(episodes * maxStepsPerEpisode * TrainingConfig.ActDim);

        int count = 0;
        for (int ep = 0; ep < episodes; ep++)
        {
            ulong seed = 0x0036_BC00UL + (ulong)ep;
            var scenario = (TrainingScenario)(ep % 5);
            slot.Reset(seed, scenario, obs);
            var teacher = new PursuitPilot(new PilotPerception(
                PerceptionProfile.Average.ApplyCanopy(agentDef.Perception),
                seed: seed ^ 0x3333_0036UL));

            for (int step = 0; step < maxStepsPerEpisode; step++)
            {
                slot.ComputeTeacherAction(teacher, act);

                for (int i = 0; i < TrainingConfig.ObsDim; i++)
                {
                    allObs.Add(obs[i]);
                }

                for (int i = 0; i < TrainingConfig.ActDim; i++)
                {
                    allAct.Add(act[i]);
                }

                count++;
                slot.Step(act, nextObs, out _, out byte term, out byte trunc, out _);
                if (term != 0 || trunc != 0)
                {
                    break;
                }

                Array.Copy(nextObs, obs, TrainingConfig.ObsDim);
            }
        }

        string? dir = Path.GetDirectoryName(Path.GetFullPath(outPath));
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        using var fs = new FileStream(outPath, FileMode.Create, FileAccess.Write, FileShare.None);
        using var bw = new BinaryWriter(fs);
        bw.Write(MagicI32);
        bw.Write((uint)count);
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

        Console.WriteLine(
            $"Exported BC dataset: episodes={episodes} samples={count} path={outPath}");
        return 0;
    }
}
