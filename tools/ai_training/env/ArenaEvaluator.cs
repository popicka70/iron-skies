using System.Text.Json;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Headless C# arena evaluator for measuring real 1v1 combat win/loss/draw rates,
/// damage dealt/taken, over-G wing snaps, and style metrics (Spec 0036 Steps 5–6).
/// </summary>
internal static class ArenaEvaluator
{
    private static readonly string[] ScenarioNames =
    {
        "Pursuit",
        "NeutralMerge",
        "DefensiveBreak",
        "EnergyRecovery",
        "DamagedFlight",
        "LowAltDogfight",
        "HighSpeedDiveCap",
        "AerobaticTerrainRecovery",
    };

    public static int Run(
        TrainingConfig config,
        string policyPath,
        int episodes,
        ulong baseSeed,
        string? jsonOutPath)
    {
        bool useTeacher = string.Equals(policyPath, "teacher", StringComparison.OrdinalIgnoreCase);
        PolicyNetwork? net = useTeacher ? null : PolicyNetwork.Load(policyPath);
        AircraftDefinition[] agentPool = BatchRunner.LoadAircraftPool(config.AssetsRoot, config.AircraftPool, config.AircraftId);
        AircraftDefinition[] oppPool = BatchRunner.LoadAircraftPool(config.AssetsRoot, config.OpponentPool, config.OpponentId);
        PolicyNetwork[]? oppPolicies = BatchRunner.LoadPolicyPool(config.OpponentPolicyPaths);
        AmmunitionCatalogue ammo = AmmunitionLoader.LoadFromDirectory(Path.Combine(config.AssetsRoot, "weapons"));

        var epConfig = config with
        {
            NumEnvs = 1,
            OpponentPolicyProb = oppPolicies is { Length: > 0 } ? 1.0 : 0.0,
        };

        var results = new EpisodeStats[episodes];
        var options = new ParallelOptions { MaxDegreeOfParallelism = Math.Max(1, config.Threads) };

        Parallel.For(0, episodes, options, ep =>
        {
            var slot = new EnvSlot(agentPool, oppPool, ammo, epConfig, oppPolicies);
            var obs = new float[TrainingConfig.ObsDim];
            var act = new float[TrainingConfig.ActDim];
            double[]? obsD = net is not null ? new double[net.ObsDim] : null;
            double[]? actD = net is not null ? new double[net.ActDim] : null;
            double[]? scratchA = net is not null ? new double[net.MaxLayerWidth] : null;
            double[]? scratchB = net is not null ? new double[net.MaxLayerWidth] : null;

            var scenario = (TrainingScenario)(ep % TrainingConfig.ScenarioCount);
            ulong epSeed = baseSeed + (ulong)ep;
            slot.Reset(epSeed, scenario, obs);
            LeadPursuitTeacher? teacher = useTeacher
                ? new LeadPursuitTeacher(config.RewardProfile)
                : null;

            for (int step = 0; step < config.MaxDecisionSteps; step++)
            {
                if (teacher is not null)
                {
                    slot.ComputeTeacherAction(teacher, act);
                }
                else
                {
                    for (int i = 0; i < TrainingConfig.ObsDim; i++)
                    {
                        obsD![i] = obs[i];
                    }

                    net!.Evaluate(obsD!, actD!, scratchA!, scratchB!);
                    for (int i = 0; i < TrainingConfig.ActDim; i++)
                    {
                        act[i] = (float)actD![i];
                    }
                }

                slot.Step(act, obs, out _, out byte term, out byte trunc, out _);
                if (term != 0 || trunc != 0)
                {
                    break;
                }
            }

            results[ep] = slot.LastStats;
        });

        int wins = 0;
        int losses = 0;
        int mutual = 0;
        int draws = 0;
        int dmgAdvEpisodes = 0;
        int wingSnaps = 0;
        int groundCrashes = 0;
        int overspeedEpisodes = 0;
        int overGSteps = 0;
        int overspeedSteps = 0;
        double maxVneRatio = 0.0;
        double maxMachRatio = 0.0;
        double totalDmgDealt = 0.0;
        double totalDmgTaken = 0.0;
        double totalSteps = 0.0;
        double totalSpeed = 0.0;
        double totalAltDelta = 0.0;
        double totalFireSteps = 0.0;

        var perScenario = new Dictionary<string, object>(TrainingConfig.ScenarioCount);
        for (int s = 0; s < TrainingConfig.ScenarioCount; s++)
        {
            int sCount = 0;
            int sWins = 0;
            int sLosses = 0;
            int sDraws = 0;
            int sDmgAdv = 0;
            int sSnaps = 0;
            int sGroundCrashes = 0;
            int sOverspeed = 0;
            double sDealt = 0.0;
            double sTaken = 0.0;
            double sSteps = 0.0;
            for (int i = 0; i < results.Length; i++)
            {
                if ((int)results[i].Scenario != s)
                {
                    continue;
                }

                sCount++;
                if (results[i].Outcome == 1) sWins++;
                else if (results[i].Outcome == 2) sLosses++;
                else sDraws++;

                if (results[i].Outcome == 1 || (results[i].Outcome == 0 && results[i].DamageDealt > results[i].DamageTaken + 10.0))
                {
                    sDmgAdv++;
                }

                if (results[i].WingSnap) sSnaps++;
                if (results[i].GroundCrash) sGroundCrashes++;
                if (results[i].OverspeedViolation) sOverspeed++;
                sDealt += results[i].DamageDealt;
                sTaken += results[i].DamageTaken;
                sSteps += results[i].Steps;
            }

            int sDecisive = sWins + sLosses;
            perScenario[ScenarioNames[s]] = new
            {
                episodes = sCount,
                wins = sWins,
                losses = sLosses,
                draws = sDraws,
                win_rate = sCount > 0 ? (double)sWins / sCount : 0.0,
                decisive_win_rate = sDecisive > 0 ? (double)sWins / sDecisive : 0.0,
                damage_advantage_rate = sCount > 0 ? (double)sDmgAdv / sCount : 0.0,
                wing_snaps = sSnaps,
                ground_crashes = sGroundCrashes,
                overspeed_episodes = sOverspeed,
                mean_damage_dealt = sCount > 0 ? sDealt / sCount : 0.0,
                mean_damage_taken = sCount > 0 ? sTaken / sCount : 0.0,
                mean_steps = sCount > 0 ? sSteps / sCount : 0.0,
            };
        }

        for (int i = 0; i < results.Length; i++)
        {
            EpisodeStats r = results[i];
            if (r.Outcome == 1) wins++;
            else if (r.Outcome == 2) losses++;
            else if (r.Outcome == 3) mutual++;
            else draws++;

            if (r.Outcome == 1 || (r.Outcome == 0 && r.DamageDealt > r.DamageTaken + 10.0))
            {
                dmgAdvEpisodes++;
            }

            if (r.WingSnap) wingSnaps++;
            if (r.GroundCrash) groundCrashes++;
            if (r.OverspeedViolation) overspeedEpisodes++;
            overGSteps += r.OverGSteps;
            overspeedSteps += r.OverspeedSteps;
            if (r.MaxVneRatio > maxVneRatio) maxVneRatio = r.MaxVneRatio;
            if (r.MaxMachRatio > maxMachRatio) maxMachRatio = r.MaxMachRatio;
            totalDmgDealt += r.DamageDealt;
            totalDmgTaken += r.DamageTaken;
            totalSteps += r.Steps;
            totalSpeed += r.MeanSpeedMs;
            totalAltDelta += r.MeanAltDeltaM;
            totalFireSteps += r.FireSteps;
        }

        int decisive = wins + losses;
        double nInv = episodes > 0 ? 1.0 / episodes : 0.0;
        var summary = new
        {
            policy = policyPath,
            opponent = oppPolicies is { Length: > 0 } ? string.Join(",", config.OpponentPolicyPaths!) : "PursuitPilot",
            episodes,
            max_steps = config.MaxDecisionSteps,
            wins,
            losses,
            mutual,
            draws,
            win_rate = wins * nInv,
            loss_rate = losses * nInv,
            draw_rate = (draws + mutual) * nInv,
            decisive_win_rate = decisive > 0 ? (double)wins / decisive : 0.0,
            damage_advantage_episodes = dmgAdvEpisodes,
            damage_advantage_rate = dmgAdvEpisodes * nInv,
            wing_snaps = wingSnaps,
            ground_crashes = groundCrashes,
            overspeed_episodes = overspeedEpisodes,
            over_g_steps = overGSteps,
            overspeed_steps = overspeedSteps,
            max_vne_ratio = maxVneRatio,
            max_mach_ratio = maxMachRatio,
            mean_damage_dealt = totalDmgDealt * nInv,
            mean_damage_taken = totalDmgTaken * nInv,
            mean_speed_ms = totalSpeed * nInv,
            mean_alt_delta_m = totalAltDelta * nInv,
            mean_steps = totalSteps * nInv,
            mean_fire_ratio = totalSteps > 0.0 ? totalFireSteps / totalSteps : 0.0,
            per_scenario = perScenario,
        };

        string json = JsonSerializer.Serialize(summary, new JsonSerializerOptions { WriteIndented = true });
        Console.WriteLine(json);
        if (!string.IsNullOrWhiteSpace(jsonOutPath))
        {
            string? dir = Path.GetDirectoryName(Path.GetFullPath(jsonOutPath));
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            File.WriteAllText(jsonOutPath, json);
        }

        return 0;
    }
}
