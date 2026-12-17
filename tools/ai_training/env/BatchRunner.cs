using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;

namespace IronSkies.AiTrainingEnv;

/// <summary>
/// Manages <see cref="TrainingConfig.NumEnvs"/> independent <see cref="EnvSlot"/> instances,
/// stepping them sequentially or with static worker partitioning so outputs are bit-identical
/// regardless of thread count. Zero allocations in <see cref="Step"/>.
/// </summary>
public sealed class BatchRunner
{
    private readonly TrainingConfig _config;
    private readonly EnvSlot[] _slots;
    private readonly float[] _obsBuffer;
    private readonly float[] _rewardBuffer;
    private readonly byte[] _terminatedBuffer;
    private readonly byte[] _truncatedBuffer;
    private readonly ulong[] _hashBuffer;
    private readonly ParallelOptions _parallelOptions;

    public BatchRunner(TrainingConfig config)
    {
        _config = config;
        AircraftDefinition[] agentPool = LoadAircraftPool(config.AssetsRoot, config.AircraftPool, config.AircraftId);
        AircraftDefinition[] oppPool = LoadAircraftPool(config.AssetsRoot, config.OpponentPool, config.OpponentId);
        PolicyNetwork[]? oppPolicies = LoadPolicyPool(config.OpponentPolicyPaths);
        AmmunitionCatalogue ammo = AmmunitionLoader.LoadFromDirectory(Path.Combine(config.AssetsRoot, "weapons"));

        _slots = new EnvSlot[config.NumEnvs];
        for (int i = 0; i < _slots.Length; i++)
        {
            _slots[i] = new EnvSlot(agentPool, oppPool, ammo, config, oppPolicies);
        }

        _obsBuffer = new float[config.NumEnvs * TrainingConfig.ObsDim];
        _rewardBuffer = new float[config.NumEnvs];
        _terminatedBuffer = new byte[config.NumEnvs];
        _truncatedBuffer = new byte[config.NumEnvs];
        _hashBuffer = new ulong[config.NumEnvs];
        _parallelOptions = new ParallelOptions
        {
            MaxDegreeOfParallelism = Math.Max(1, config.Threads),
        };
    }

    public int NumEnvs => _config.NumEnvs;
    public ReadOnlySpan<float> Observations => _obsBuffer;
    public ReadOnlySpan<float> Rewards => _rewardBuffer;
    public ReadOnlySpan<byte> Terminated => _terminatedBuffer;
    public ReadOnlySpan<byte> Truncated => _truncatedBuffer;
    public ReadOnlySpan<ulong> Hashes => _hashBuffer;

    internal EnvSlot SlotAt(int index) => _slots[index];

    internal static AircraftDefinition[] LoadAircraftPool(
        string assetsRoot,
        IReadOnlyList<string>? pool,
        string fallbackId)
    {
        string aircraftRoot = Path.Combine(assetsRoot, "aircraft");
        IReadOnlyList<string> ids = pool is { Count: > 0 } ? pool : new[] { fallbackId };
        var defs = new AircraftDefinition[ids.Count];
        for (int i = 0; i < ids.Count; i++)
        {
            defs[i] = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, ids[i]));
        }

        return defs;
    }

    internal static PolicyNetwork[]? LoadPolicyPool(IReadOnlyList<string>? paths)
    {
        if (paths is null || paths.Count == 0)
        {
            return null;
        }

        var nets = new PolicyNetwork[paths.Count];
        for (int i = 0; i < paths.Count; i++)
        {
            nets[i] = PolicyNetwork.Load(paths[i]);
        }

        return nets;
    }

    public void Reset(ReadOnlySpan<ulong> seeds, ReadOnlySpan<byte> scenarioOverrides)
    {
        int n = _slots.Length;
        for (int i = 0; i < n; i++)
        {
            ulong seed = i < seeds.Length ? seeds[i] : (ulong)(i + 1);
            TrainingScenario sc = i < scenarioOverrides.Length && scenarioOverrides[i] <= (byte)TrainingScenario.DamagedFlight
                ? (TrainingScenario)scenarioOverrides[i]
                : _config.DefaultScenario;
            _hashBuffer[i] = _slots[i].Reset(seed, sc, _obsBuffer.AsSpan(i * TrainingConfig.ObsDim, TrainingConfig.ObsDim));
        }
    }

    public void Step(float[] actions)
    {
        if (actions.Length < _slots.Length * TrainingConfig.ActDim)
        {
            throw new ArgumentException("Action buffer too small for batch.", nameof(actions));
        }

        int n = _slots.Length;
        if (_config.Threads <= 1 || n <= 1)
        {
            for (int i = 0; i < n; i++)
            {
                StepSlot(i, actions);
            }
            return;
        }

        Parallel.For(0, n, _parallelOptions, i => StepSlot(i, actions));
    }

    private void StepSlot(int i, float[] actions)
    {
        _slots[i].Step(
            actions.AsSpan(i * TrainingConfig.ActDim, TrainingConfig.ActDim),
            _obsBuffer.AsSpan(i * TrainingConfig.ObsDim, TrainingConfig.ObsDim),
            out _rewardBuffer[i],
            out _terminatedBuffer[i],
            out _truncatedBuffer[i],
            out _hashBuffer[i]);
    }
}
