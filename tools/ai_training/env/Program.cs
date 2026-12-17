using System.Diagnostics;
using System.Globalization;
using IronSkies.FlightModel.Math;

namespace IronSkies.AiTrainingEnv;

internal static class Program
{
    private static int Main(string[] args)
    {
        bool ipc = false;
        bool selfTest = false;
        bool arena = false;
        string? exportBcPath = null;
        string? importReplayPath = null;
        string? outPath = null;
        string? daggerPolicyPath = null;
        string? policyPath = null;
        string? jsonOutPath = null;
        string teacherKind = "lead";
        int bcEpisodes = 150;
        int arenaEpisodes = 50;
        ulong seed = 77001UL;
        int numEnvs = 16;
        int threads = 1;
        int maxSteps = 30 * 60;
        string? aircraftOverride = null;
        string aircraft = "spitfire-mk9";
        string opponent = "bf109-g6";
        string[]? aircraftPool = null;
        string[]? opponentPool = null;
        string[]? opponentPolicyPaths = null;
        double opponentPolicyProb = 0.0;
        TrainingScenario scenario = TrainingScenario.NeutralMerge;
        RewardProfile rewardProfile = RewardProfile.Balanced;
        CurriculumMode curriculumMode = CurriculumMode.Standard;
        bool oppPerceives = true;

        for (int i = 0; i < args.Length; i++)
        {
            switch (args[i])
            {
                case "--ipc":
                    ipc = true;
                    break;
                case "--self-test":
                    selfTest = true;
                    break;
                case "--arena":
                    arena = true;
                    break;
                case "--policy" when i + 1 < args.Length:
                    policyPath = args[++i];
                    break;
                case "--json-out" when i + 1 < args.Length:
                    jsonOutPath = args[++i];
                    break;
                case "--episodes" when i + 1 < args.Length:
                    arenaEpisodes = int.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--seed" when i + 1 < args.Length:
                    seed = ulong.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--export-bc" when i + 1 < args.Length:
                    exportBcPath = args[++i];
                    break;
                case "--import-replay" when i + 1 < args.Length:
                    importReplayPath = args[++i];
                    break;
                case "--out" when i + 1 < args.Length:
                    outPath = args[++i];
                    break;
                case "--dagger-policy" when i + 1 < args.Length:
                    daggerPolicyPath = args[++i];
                    break;
                case "--teacher" when i + 1 < args.Length:
                    teacherKind = args[++i];
                    break;
                case "--bc-episodes" when i + 1 < args.Length:
                    bcEpisodes = int.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--envs" when i + 1 < args.Length:
                    numEnvs = int.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--threads" when i + 1 < args.Length:
                    threads = int.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--max-steps" when i + 1 < args.Length:
                    maxSteps = int.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--aircraft" when i + 1 < args.Length:
                    aircraft = args[++i];
                    aircraftOverride = aircraft;
                    break;
                case "--opponent" when i + 1 < args.Length:
                    opponent = args[++i];
                    break;
                case "--aircraft-pool" when i + 1 < args.Length:
                    aircraftPool = SplitCsv(args[++i]);
                    break;
                case "--opponent-pool" when i + 1 < args.Length:
                    opponentPool = SplitCsv(args[++i]);
                    break;
                case "--opponent-policy" when i + 1 < args.Length:
                    opponentPolicyPaths = SplitCsv(args[++i]);
                    if (opponentPolicyProb <= 0.0)
                    {
                        opponentPolicyProb = 1.0;
                    }
                    break;
                case "--opponent-policy-prob" when i + 1 < args.Length:
                    opponentPolicyProb = double.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--reward-profile" when i + 1 < args.Length:
                    rewardProfile = ParseRewardProfile(args[++i]);
                    break;
                case "--curriculum" when i + 1 < args.Length:
                    curriculumMode = ParseCurriculumMode(args[++i]);
                    break;
                case "--scenario" when i + 1 < args.Length:
                    scenario = (TrainingScenario)byte.Parse(args[++i], CultureInfo.InvariantCulture);
                    break;
                case "--all-seeing-opponent":
                    oppPerceives = false;
                    break;
            }
        }

        string assetsRoot = FindAssetsRoot(AppContext.BaseDirectory);
        var config = new TrainingConfig
        {
            NumEnvs = Math.Max(1, numEnvs),
            Threads = Math.Max(1, threads),
            MaxDecisionSteps = Math.Max(1, maxSteps),
            AircraftId = aircraft,
            OpponentId = opponent,
            AircraftPool = aircraftPool,
            OpponentPool = opponentPool,
            DefaultScenario = scenario,
            RewardProfile = rewardProfile,
            CurriculumMode = curriculumMode,
            OpponentPerceives = oppPerceives,
            OpponentPolicyPaths = opponentPolicyPaths,
            OpponentPolicyProb = Math.Clamp(opponentPolicyProb, 0.0, 1.0),
            AssetsRoot = assetsRoot,
        };

        if (arena)
        {
            if (string.IsNullOrWhiteSpace(policyPath))
            {
                Console.Error.WriteLine("--arena requires --policy <path.ispn>");
                return 1;
            }

            return ArenaEvaluator.Run(config, policyPath, Math.Max(1, arenaEpisodes), seed, jsonOutPath);
        }

        if (importReplayPath is not null)
        {
            if (string.IsNullOrWhiteSpace(outPath))
            {
                Console.Error.WriteLine("--import-replay requires --out <path.isbc>");
                return 1;
            }

            return ReplayToBcConverter.Convert(assetsRoot, importReplayPath, outPath, aircraftOverride);
        }

        if (exportBcPath is not null)
        {
            return BcDatasetExporter.Export(config, exportBcPath, Math.Max(1, bcEpisodes), Math.Max(1, maxSteps), teacherKind, daggerPolicyPath);
        }

        if (ipc)
        {
            var runner = new BatchRunner(config);
            return BinaryIpcServer.Run(runner);
        }

        if (selfTest || args.Length == 0)
        {
            return RunSelfTest(assetsRoot);
        }

        Console.Error.WriteLine("Usage: TrainingEnv [--ipc | --self-test | --arena --policy <path> | --export-bc <path>]");
        return 1;
    }

    private static string[]? SplitCsv(string raw)
    {
        string[] parts = raw.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        return parts.Length > 0 ? parts : null;
    }

    private static RewardProfile ParseRewardProfile(string raw) => raw.Trim().ToLowerInvariant() switch
    {
        "turn" or "turnfighter" or "turn_fighter" => RewardProfile.TurnFighter,
        "bnz" or "boomandzoom" or "boom_and_zoom" => RewardProfile.BoomAndZoom,
        "survivor" or "survivalfirst" or "survival_first" => RewardProfile.SurvivalFirst,
        _ => RewardProfile.Balanced,
    };

    private static CurriculumMode ParseCurriculumMode(string raw) => raw.Trim().ToLowerInvariant() switch
    {
        "gunnery" => CurriculumMode.Gunnery,
        "gunnery_drone" or "gunnerydrone" => CurriculumMode.GunneryDrone,
        "envelope" => CurriculumMode.Envelope,
        _ => CurriculumMode.Standard,
    };

    private static int RunSelfTest(string assetsRoot)
    {
        // 1. Verify all 8 scenarios + bit-exact determinism across two runs and threads=1 vs threads=4.
        const int n = TrainingConfig.ScenarioCount;
        const int steps = 80;
        var seeds = new ulong[n];
        var scenarios = new byte[n];
        for (int i = 0; i < n; i++)
        {
            seeds[i] = 1000UL + (ulong)i;
            scenarios[i] = (byte)(i % TrainingConfig.ScenarioCount);
        }

        var actions = new float[n * TrainingConfig.ActDim];
        var rng = new DeterministicRandom(0x0036_7E57UL);

        ulong[] runA = RunBatchSequence(assetsRoot, n, threads: 1, maxSteps: 50, seeds, scenarios, steps, actions, rng);
        rng = new DeterministicRandom(0x0036_7E57UL);
        ulong[] runB = RunBatchSequence(assetsRoot, n, threads: 1, maxSteps: 50, seeds, scenarios, steps, actions, rng);
        rng = new DeterministicRandom(0x0036_7E57UL);
        ulong[] runMt = RunBatchSequence(assetsRoot, n, threads: 4, maxSteps: 50, seeds, scenarios, steps, actions, rng);

        for (int i = 0; i < n; i++)
        {
            if (runA[i] != runB[i] || runA[i] != runMt[i])
            {
                Console.Error.WriteLine($"Determinism mismatch at slot {i}: A={runA[i]:X16} B={runB[i]:X16} MT={runMt[i]:X16}");
                return 2;
            }
        }

        // 2. Measure batched throughput on available cores.
        int benchEnvs = 32;
        int benchThreads = Math.Min(Environment.ProcessorCount, 8);
        var benchCfg = new TrainingConfig
        {
            NumEnvs = benchEnvs,
            Threads = benchThreads,
            MaxDecisionSteps = 30 * 30,
            AssetsRoot = assetsRoot,
        };
        var benchRunner = new BatchRunner(benchCfg);
        var bSeeds = new ulong[benchEnvs];
        var bScen = new byte[benchEnvs];
        for (int i = 0; i < benchEnvs; i++)
        {
            bSeeds[i] = 5000UL + (ulong)i;
            bScen[i] = (byte)(i % TrainingConfig.ScenarioCount);
        }
        var bAct = new float[benchEnvs * TrainingConfig.ActDim];
        for (int i = 0; i < bAct.Length; i++)
        {
            bAct[i] = (float)(rng.NextDouble() * 2.0 - 1.0);
        }

        benchRunner.Reset(bSeeds, bScen);
        for (int w = 0; w < 20; w++)
        {
            benchRunner.Step(bAct);
        }

        const int benchSteps = 400;
        var sw = Stopwatch.StartNew();
        for (int s = 0; s < benchSteps; s++)
        {
            benchRunner.Step(bAct);
        }
        sw.Stop();

        double decisionsPerSec = (benchEnvs * (double)benchSteps) / sw.Elapsed.TotalSeconds;
        Console.WriteLine($"TrainingEnv self-test OK: envs={n} hash[0]={runA[0]:X16} hash[4]={runA[4]:X16} " +
            $"throughput={decisionsPerSec:N0} decisions/s ({benchEnvs} envs, {benchThreads} threads)");
        return 0;
    }

    private static ulong[] RunBatchSequence(
        string assetsRoot,
        int n,
        int threads,
        int maxSteps,
        ulong[] seeds,
        byte[] scenarios,
        int steps,
        float[] actions,
        DeterministicRandom rng)
    {
        var runner = new BatchRunner(new TrainingConfig
        {
            NumEnvs = n,
            Threads = threads,
            MaxDecisionSteps = maxSteps,
            AssetsRoot = assetsRoot,
        });
        runner.Reset(seeds, scenarios);
        for (int s = 0; s < steps; s++)
        {
            for (int i = 0; i < actions.Length; i++)
            {
                actions[i] = (float)(rng.NextDouble() * 2.0 - 1.0);
            }
            runner.Step(actions);
            ReadOnlySpan<float> obs = runner.Observations;
            for (int k = 0; k < obs.Length; k++)
            {
                if (!float.IsFinite(obs[k]))
                {
                    throw new InvalidOperationException($"Non-finite observation at step {s}, idx {k}");
                }
            }
        }
        return runner.Hashes.ToArray();
    }

    private static string FindAssetsRoot(string from)
    {
        for (var dir = new DirectoryInfo(from); dir is not null; dir = dir.Parent)
        {
            string candidate = Path.Combine(dir.FullName, "game", "assets");
            if (File.Exists(Path.Combine(dir.FullName, "AGENTS.md"))
                && Directory.Exists(Path.Combine(candidate, "aircraft")))
            {
                return candidate;
            }
        }
        throw new DirectoryNotFoundException("game/assets directory not found above " + from);
    }
}
