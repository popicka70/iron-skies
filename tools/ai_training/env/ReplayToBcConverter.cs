using IronSkies.FlightModel;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Replay;
using IronSkies.FlightModel.World;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Converts a local opt-in <c>ISRP</c> v3–v6 flight replay into an <c>ISBC</c> v1
/// behavioral-cloning dataset for imitation fine-tuning (Spec 0036 Step 7).
/// Strictly local, zero network collection, zero personal data.
/// </summary>
internal static class ReplayToBcConverter
{
    public static int Convert(
        string assetsRoot,
        string replayPath,
        string outPath,
        string? aircraftOverride = null)
    {
        if (!File.Exists(replayPath))
        {
            Console.Error.WriteLine($"Replay file not found: {replayPath}");
            return 1;
        }

        byte[] raw = File.ReadAllBytes(replayPath);
        if (!ReplayCodec.TryDecode(raw, out ReplayData? replay) || replay is null)
        {
            Console.Error.WriteLine($"Failed to decode ISRP replay: {replayPath}");
            return 1;
        }

        string aircraftId = string.IsNullOrWhiteSpace(aircraftOverride) ? replay.AircraftId : aircraftOverride;
        string aircraftDir = Path.Combine(assetsRoot, "aircraft", aircraftId);
        if (!Directory.Exists(aircraftDir))
        {
            Console.Error.WriteLine($"Aircraft directory not found for '{aircraftId}': {aircraftDir}");
            return 1;
        }

        AircraftDefinition def = AircraftLoader.LoadFromDirectory(aircraftDir);
        AmmunitionCatalogue ammo = AmmunitionLoader.LoadFromDirectory(Path.Combine(assetsRoot, "weapons"));

        var sim = new AircraftSimulator(
            def,
            replay.InitialState,
            FlatGround.Instance,
            0x0036_5707UL,
            ammoCatalogue: ammo);
        sim.Health = replay.InitialHealth > 0.0 ? replay.InitialHealth : def.StructuralHealth;

        double dt = replay.Dt > 1e-6 ? replay.Dt : TrainingConfig.PhysicsDt;
        int stride = Math.Max(1, (int)Math.Round(TrainingConfig.DecisionDt / dt));
        int sampleCapacity = Math.Max(1, replay.Frames.Length / stride + 1);

        var obsScratch = new double[PolicyObservationBuilder.ObservationDim];
        var allObs = new List<float>(sampleCapacity * TrainingConfig.ObsDim);
        var allAct = new List<float>(sampleCapacity * TrainingConfig.ActDim);

        double initialAmmo = sim.Weapons.TotalAmmo;
        double lastThrottle = replay.Frames.Length > 0 ? replay.Frames[0].Throttle : 0.75;
        int sampleCount = 0;

        for (int i = 0; i < replay.Frames.Length; i++)
        {
            Controls c = replay.Frames[i].Clamped();
            if (i % stride == 0)
            {
                PolicyObservationBuilder.WriteFromSimulator(
                    obsScratch,
                    sim,
                    perception: null,
                    lastThrottle: lastThrottle,
                    initialAmmo: initialAmmo,
                    directToTarget: Vec3.Zero,
                    directTargetVelocityEnu: Vec3.Zero);
                // Clear contact channels when converting solo flight replays (unknown contact).
                obsScratch.AsSpan(22, 10).Clear();

                for (int k = 0; k < TrainingConfig.ObsDim; k++)
                {
                    allObs.Add((float)obsScratch[k]);
                }

                allAct.Add((float)DeterministicMath.Clamp(c.Elevator, -1.0, 1.0));
                allAct.Add((float)DeterministicMath.Clamp(c.Aileron, -1.0, 1.0));
                allAct.Add((float)DeterministicMath.Clamp(c.Rudder, -1.0, 1.0));
                allAct.Add((float)DeterministicMath.Clamp(c.Throttle * 2.0 - 1.0, -1.0, 1.0));
                allAct.Add(c.Fire ? 0.95f : -0.35f);
                sampleCount++;
            }

            lastThrottle = c.Throttle;
            sim.Step(c, dt);
            if (sim.Crashed || sim.Destroyed || !sim.State.IsFinite)
            {
                break;
            }
        }

        BcDatasetExporter.WriteIsbc(outPath, sampleCount, allObs, allAct);
        Console.WriteLine(
            $"Imported ISRP replay '{replayPath}' ({aircraftId}, {replay.Frames.Length} frames) -> {sampleCount} ISBC samples at '{outPath}'");
        return 0;
    }
}
