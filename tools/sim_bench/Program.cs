// Spec 0036 step 1 — measure AircraftSimulator.Step throughput to size RL training.
//
// Scenarios (all flat earth, null environment, 240 Hz physics like the game):
//   single  — one aircraft per type flying smooth scripted manoeuvres (an RL-like
//             control signal, not steady cruise); episode resets on crash, low altitude,
//             non-finite state or 120 s simulated.
//   pursuit — 1v1 environment: two Spitfire Mk IX simulators, each driven by
//             PursuitPilot against the other (two Step calls + two Compute calls per tick),
//             once all-seeing and once through PilotPerception (spec 0036 step 2).
//   scaling — the single Spitfire scenario on 1..N independent threads (one simulator
//             per thread). Parallelism lives only in this harness; the flight model
//             itself stays single-threaded and deterministic.
//
// Usage: dotnet run -c Release --project tools/sim_bench -- [--seconds 3] [--json out.json]
using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

const double Dt = 1.0 / 240.0;
const double EpisodeSeconds = 120.0;
const int DecisionHz = 30;
const int TicksPerDecision = 240 / DecisionHz;

double measureSeconds = 3.0;
string? jsonPath = null;
for (int i = 0; i < args.Length; i++)
{
    if (args[i] == "--seconds" && i + 1 < args.Length)
    {
        measureSeconds = double.Parse(args[++i], CultureInfo.InvariantCulture);
    }
    else if (args[i] == "--json" && i + 1 < args.Length)
    {
        jsonPath = args[++i];
    }
}

string repo = FindRepoRoot(AppContext.BaseDirectory);
string aircraftDir = Path.Combine(repo, "game", "assets", "aircraft");
string[] types = ["spitfire-mk9", "bf109-g6", "fw190-a8", "p51d-25", "me262-a1a", "b17g"];

Console.WriteLine($"# sim_bench — {Environment.ProcessorCount} logical CPUs, .NET {Environment.Version}, " +
    $"measure {measureSeconds:F1} s per case, dt = 1/240 s");
Console.WriteLine();

var results = new List<Result>();

Console.WriteLine("## single (one simulator, scripted manoeuvres, 1 thread)");
Console.WriteLine();
Console.WriteLine("| aircraft | steps/s | µs/step | × real time | resets | G min/max | TAS min/max m/s | alt min m |");
Console.WriteLine("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |");
foreach (string type in types)
{
    AircraftDefinition def = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftDir, type));
    var r = RunSingle(def, type, measureSeconds);
    results.Add(r);
    PrintRow(r);
}
Console.WriteLine();

Console.WriteLine("## pursuit (1v1 env: 2 × Step + 2 × PursuitPilot.Compute per tick, 1 thread)");
Console.WriteLine();
Console.WriteLine("| case | aircraft-steps/s | env ticks/s | µs/env tick | resets |");
Console.WriteLine("| --- | ---: | ---: | ---: | ---: |");
{
    AircraftDefinition def = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftDir, "spitfire-mk9"));
    foreach (bool perceive in new[] { false, true })
    {
        var r = RunPursuit(def, measureSeconds, perceive);
        results.Add(r);
        Console.WriteLine($"| {r.Case} | {r.StepsPerSecond:N0} | {r.StepsPerSecond / 2:N0} | " +
            $"{2e6 / r.StepsPerSecond:F2} | {r.Resets} |");
    }
}
Console.WriteLine();

Console.WriteLine("## scaling (spitfire-mk9 single scenario, independent threads)");
Console.WriteLine();
Console.WriteLine("| threads | total steps/s | per-thread steps/s | efficiency |");
Console.WriteLine("| ---: | ---: | ---: | ---: |");
{
    AircraftDefinition def = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftDir, "spitfire-mk9"));
    double baseline = 0.0;
    foreach (int threads in ThreadCounts(Environment.ProcessorCount))
    {
        var r = RunScaling(def, threads, measureSeconds);
        results.Add(r);
        if (threads == 1)
        {
            baseline = r.StepsPerSecond;
        }
        double perThread = r.StepsPerSecond / threads;
        Console.WriteLine($"| {threads} | {r.StepsPerSecond:N0} | {perThread:N0} | {perThread / baseline:P0} |");
    }
}
Console.WriteLine();

Result best = results.Where(r => r.Case.StartsWith("scaling", StringComparison.Ordinal))
    .OrderByDescending(r => r.StepsPerSecond).First();
Result pursuit = results.Single(r => r.Case == "pursuit-spitfire-mk9-1v1");
double pursuitScale = best.StepsPerSecond / results.Single(r => r.Case == "scaling-1").StepsPerSecond;
double envTicksAllCores = pursuit.StepsPerSecond / 2 * pursuitScale;
double decisionsPerSecond = envTicksAllCores / TicksPerDecision;
Console.WriteLine("## RL budget estimate (1v1 env, 30 Hz decisions = 8 physics ticks, all cores)");
Console.WriteLine();
Console.WriteLine($"- env ticks/s (pursuit × {pursuitScale:F1} scaling): {envTicksAllCores:N0}");
Console.WriteLine($"- agent decisions/s: {decisionsPerSecond:N0}  (× 2 agents in self-play)");
foreach (double target in new[] { 1e7, 1e8, 1e9 })
{
    double minutes = target / decisionsPerSecond / 60.0;
    Console.WriteLine($"- {target:0e0} decisions: {minutes:F1} min of pure simulation " +
        "(excluding policy inference, env bridge and learner time)");
}

if (jsonPath is not null)
{
    File.WriteAllText(jsonPath, JsonSerializer.Serialize(new
    {
        cpus = Environment.ProcessorCount,
        dotnet = Environment.Version.ToString(),
        measureSeconds,
        results,
        envTicksAllCores,
        decisionsPerSecond,
    }, new JsonSerializerOptions { WriteIndented = true }));
}

return;

static void PrintRow(Result r) =>
    Console.WriteLine($"| {r.Case} | {r.StepsPerSecond:N0} | {1e6 / r.StepsPerSecond:F2} | " +
        $"{r.StepsPerSecond * Dt:N0} | {r.Resets} | {r.Envelope?.MinG:F1} / {r.Envelope?.MaxG:F1} | " +
        $"{r.Envelope?.MinSpeed:F0} / {r.Envelope?.MaxSpeed:F0} | {r.Envelope?.MinAltitude:F0} |");

static IEnumerable<int> ThreadCounts(int cpus)
{
    for (int t = 1; t < cpus; t *= 2)
    {
        yield return t;
    }
    yield return cpus;
}

static Controls Manoeuvre(double t, int phase)
{
    // Smooth, aperiodic stick inputs: hard turns, reversals and pulls, like an
    // exploring RL policy. Phase offsets keep threads/episodes decorrelated.
    double p = phase * 0.37;
    return new Controls(
        Elevator: 0.15 + 0.35 * DeterministicMath.Sin(0.9 * t + p) + 0.1 * DeterministicMath.Sin(2.3 * t),
        Aileron: 0.6 * DeterministicMath.Sin(0.5 * t + 2.0 * p) * DeterministicMath.Sin(1.7 * t),
        Rudder: 0.15 * DeterministicMath.Sin(1.1 * t + p),
        Throttle: 0.85 + 0.15 * DeterministicMath.Sin(0.2 * t),
        GearDown: 0.0,
        Fire: false);
}

static bool NeedsReset(AircraftSimulator sim, double t) =>
    t >= EpisodeSeconds || sim.Crashed || sim.Destroyed || !sim.State.IsFinite
    || sim.State.Position.Z < 300.0;

static AircraftState Spawn(AircraftDefinition def, int episode) =>
    AircraftState.CreateAirborne(def, 3000.0 + 100.0 * (episode % 7), 140.0, 0.3 * episode);

static Result RunSingle(AircraftDefinition def, string label, double seconds)
{
    var sim = new AircraftSimulator(def, Spawn(def, 0));
    int episode = 0;
    double t = 0.0;
    long resets = 0;
    var env = new Envelope();

    void Tick()
    {
        sim.Step(Manoeuvre(t, episode), Dt);
        t += Dt;
        env.Observe(sim);
        if (NeedsReset(sim, t))
        {
            episode++;
            resets++;
            t = 0.0;
            sim = new AircraftSimulator(def, Spawn(def, episode));
        }
    }

    for (int i = 0; i < 240 * 20; i++)
    {
        Tick(); // JIT / tiered-PGO warm-up
    }
    resets = 0;
    env = new Envelope();

    long steps = 0;
    var sw = Stopwatch.StartNew();
    while (sw.Elapsed.TotalSeconds < seconds)
    {
        for (int i = 0; i < 2400; i++)
        {
            Tick();
        }
        steps += 2400;
    }
    sw.Stop();
    return new Result(label, steps / sw.Elapsed.TotalSeconds, resets, env);
}

static Result RunPursuit(AircraftDefinition def, double seconds, bool perceive)
{
    AircraftSimulator a = null!, b = null!;
    PursuitPilot pa = null!, pb = null!;
    int episode = 0;
    double t = 0.0;
    long resets = 0;

    void Reset()
    {
        a = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 3000.0, 140.0, 0.0, 0.0, 0.0));
        b = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 3200.0, 140.0,
            DeterministicMath.Pi, 300.0 + 50.0 * (episode % 5), 2500.0));
        pa = perceive ? new PursuitPilot(new PilotPerception(seed: 1UL + (ulong)episode)) : new PursuitPilot();
        pb = perceive ? new PursuitPilot(new PilotPerception(seed: 1000UL + (ulong)episode)) : new PursuitPilot();
        t = 0.0;
    }

    void Tick()
    {
        Controls ca = pa.Compute(a.State, b.State, Dt, null, a.Telemetry.LoadFactorG);
        Controls cb = pb.Compute(b.State, a.State, Dt, null, b.Telemetry.LoadFactorG);
        a.Step(ca, Dt);
        b.Step(cb, Dt);
        t += Dt;
        if (NeedsReset(a, t) || NeedsReset(b, t))
        {
            episode++;
            resets++;
            Reset();
        }
    }

    Reset();
    for (int i = 0; i < 240 * 20; i++)
    {
        Tick();
    }
    resets = 0;

    long ticks = 0;
    var sw = Stopwatch.StartNew();
    while (sw.Elapsed.TotalSeconds < seconds)
    {
        for (int i = 0; i < 2400; i++)
        {
            Tick();
        }
        ticks += 2400;
    }
    sw.Stop();
    return new Result(perceive ? "pursuit-spitfire-mk9-1v1-perception" : "pursuit-spitfire-mk9-1v1",
        2 * ticks / sw.Elapsed.TotalSeconds, resets);
}

static Result RunScaling(AircraftDefinition def, int threads, double seconds)
{
    var perThread = new Result[threads];
    var workers = new Thread[threads];
    using var start = new ManualResetEventSlim(false);
    for (int i = 0; i < threads; i++)
    {
        int idx = i;
        workers[i] = new Thread(() =>
        {
            start.Wait();
            perThread[idx] = RunSingle(def, "w", seconds);
        });
        workers[i].Start();
    }
    start.Set();
    foreach (Thread w in workers)
    {
        w.Join();
    }
    return new Result($"scaling-{threads}", perThread.Sum(r => r.StepsPerSecond), perThread.Sum(r => r.Resets));
}

static string FindRepoRoot(string from)
{
    for (var dir = new DirectoryInfo(from); dir is not null; dir = dir.Parent)
    {
        if (File.Exists(Path.Combine(dir.FullName, "AGENTS.md"))
            && Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "aircraft")))
        {
            return dir.FullName;
        }
    }
    throw new DirectoryNotFoundException("repository root (AGENTS.md) not found above " + from);
}

internal sealed record Result(string Case, double StepsPerSecond, long Resets, Envelope? Envelope = null);

/// <summary>Flight envelope actually visited, to prove the benchmark manoeuvres
/// (a trivially steady or crashed state would make the timing meaningless).</summary>
internal sealed class Envelope
{
    public double MinG { get; private set; } = double.MaxValue;
    public double MaxG { get; private set; } = double.MinValue;
    public double MinSpeed { get; private set; } = double.MaxValue;
    public double MaxSpeed { get; private set; } = double.MinValue;
    public double MinAltitude { get; private set; } = double.MaxValue;

    public void Observe(AircraftSimulator sim)
    {
        FlightTelemetry tm = sim.Telemetry;
        MinG = System.Math.Min(MinG, tm.LoadFactorG);
        MaxG = System.Math.Max(MaxG, tm.LoadFactorG);
        MinSpeed = System.Math.Min(MinSpeed, tm.SpeedMs);
        MaxSpeed = System.Math.Max(MaxSpeed, tm.SpeedMs);
        MinAltitude = System.Math.Min(MinAltitude, sim.State.Position.Z);
    }
}
