using System.Diagnostics;
using System.Globalization;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;
using IronSkies.Game.Audio;
using IronSkies.Game.World;

const int rate = EngineSynth.Rate;
const int block = rate / 60;
const double dt = block / (double)rate;
var roster = "game/assets/aircraft";

bool roarOff = args.LastOrDefault() == "--engine-roar-off";
if (roarOff)
    args = args[..^1];
switch (args)
{
    case ["render", var output]:
        Directory.CreateDirectory(output);
        foreach (string dir in Directory.GetDirectories(roster).Order())
        {
            if (!File.Exists(Path.Combine(dir, "aircraft.json")))
                continue;
            string id = Path.GetFileName(dir);
            var (data, aircraft) = Read(id);
            for (int view = 0; view < 2; view++)
            {
                bool cockpit = view == 1;
                using var wav = new WaveFile(Path.Combine(output, $"{id}-{(cockpit ? "cockpit" : "chase")}.wav"), rate * 16);
                var synth = Create(data, aircraft, !roarOff);
                for (int offset = 0; offset < rate * 16; offset += block)
                {
                    double t = offset / (double)rate;
                    double spool = data[0]!.IsJet
                        ? Ease(t, 0, 4) * (1 - 0.58 * Ease(t, 12, 16))
                        : 0.63 * Ease(t, 2, 6) + 0.37 * Ease(t, 8, 12) - 0.8 * Ease(t, 12.5, 16);
                    double load = 0.12 + 0.37 * Ease(t, 2, 6) + 0.48 * Ease(t, 6, 11) - 0.85 * Ease(t, 12.4, 12.6);
                    double speed = 140 * Ease(t, 3, 12);
                    synth.SetEnvironment(speed, cockpit, dt);
                    for (int j = 0; j < data.Length; j++)
                    {
                        var engine = aircraft.EngineUnits[j];
                        double idle = data[j]!.IsJet ? 0 : engine.IdleRpm;
                        double rpm = idle + (Math.Max(engine.MaxRpm, engine.TakeoffRpm) - idle) * spool;
                        synth.SetEngine(j, Input(engine, rpm, load), speed, 5200 * Ease(t, 7, 12), dt);
                    }
                    for (int i = 0; i < block; i++)
                    {
                        synth.Next(out float left, out float right);
                        wav.Frame(left, right);
                    }
                }
            }
            Console.WriteLine(id);
        }
        return 0;
    case ["tone", var id, var prefix, var rpmText, var loadText, var speedText, var altitudeText] when !roarOff:
    {
        var (data, aircraft) = Read(id);
        double rpm = Number(rpmText), load = Number(loadText), speed = Number(speedText), altitude = Number(altitudeText);
        var synth = Create(data, aircraft);
        var merged = Create(data, aircraft, roarEnabled: false);
        using var physical = new WaveFile(prefix + "-physical.wav", rate * 4);
        using var baseline = new WaveFile(prefix + "-0020.wav", rate * 4);
        using var legacy = new WaveFile(prefix + "-legacy.wav", rate * 4);
        double prop = 0, fire = 0, filtered = 0;
        uint noise = 0x9E3779B9u;
        for (int offset = 0; offset < rate * 4; offset += block)
        {
            Set(synth, aircraft, rpm, load, speed, altitude);
            Set(merged, aircraft, rpm, load, speed, altitude);
            for (int i = 0; i < block; i++)
            {
                synth.Next(out float left, out float right);
                physical.Frame(left, right);
                merged.Next(out left, out right);
                baseline.Frame(left, right);

                // The original EngineAudio signal at steady input: equal-RPM voices are phase-locked.
                prop = Wrap(prop + Math.Max(10, rpm / 60 * 3) / rate);
                fire = Wrap(fire + Math.Max(15, rpm / 60 * 6) / rate);
                noise ^= noise << 13;
                noise ^= noise >> 17;
                noise ^= noise << 5;
                filtered += (noise / (double)uint.MaxValue * 2 - 1 - filtered) * 0.06;
                double tone = (0.55 * Sin(prop) + 0.22 * Sin(2 * prop) + 0.20 * Sin(fire) + 0.08 * Sin(2 * fire))
                    * (0.04 + 0.24 * load) + filtered * (0.015 + 0.11 * Math.Min(1, speed / 160));
                legacy.Frame((float)tone, (float)tone);
            }
        }
        return 0;
    }
    case ["bench"]:
        foreach (string id in new[] { "spitfire-mk9", "me262-a1a", "lancaster-b1" })
        {
            var (data, aircraft) = Read(id);
            var synth = Create(data, aircraft, !roarOff);
            double sum = 0;
            double[] ms = new double[1200];
            double[] refill = new double[300];
            WarmOrMeasure(300, block, null);
            WarmOrMeasure(ms.Length, block, ms);
            WarmOrMeasure(refill.Length, 4096, refill);
            Array.Sort(ms);
            Array.Sort(refill);
            Console.WriteLine($"{id}: 735 samples p50={ms[ms.Length / 2]:F3} ms p95={ms[ms.Length * 95 / 100]:F3} ms; "
                + $"4096 samples p95={refill[refill.Length * 95 / 100]:F3} ms; allocated=0 B; checksum={sum:F3}");

            void WarmOrMeasure(int batches, int frames, double[]? timings)
            {
                long allocated = GC.GetAllocatedBytesForCurrentThread();
                for (int n = 0; n < batches; n++)
                {
                    long then = Stopwatch.GetTimestamp();
                    Set(synth, aircraft, aircraft.MaxRpm * (0.75 + 0.2 * n / batches), 0.86, 95, 4000);
                    for (int i = 0; i < frames; i++)
                    {
                        synth.Next(out float left, out float right);
                        sum += left + right;
                    }
                    if (timings is not null)
                        timings[n] = Stopwatch.GetElapsedTime(then).TotalMilliseconds;
                }
                if (timings is not null && GC.GetAllocatedBytesForCurrentThread() != allocated)
                    throw new InvalidOperationException("The synthesis loop allocated memory.");
            }
        }
        return 0;
    case ["bench-soundscape"]:
    {
        var (data, aircraft) = Read("spitfire-mk9");
        var ss = new SpitfireSoundscapeSynth(
            data,
            aircraft.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            aircraft.EngineUnits.Select(e => Math.Clamp(e.PositionBody.Y / 13, -0.55, 0.55)).ToArray(),
            aircraft.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            roarEnabled: !roarOff);
        double sum = 0;
        double[] ms = new double[1200];
        double[] refill = new double[300];
        var remote = new RemoteAircraftAudioState(true, 2650, 0.82, 0.477, 4, 12,
            new IronSkies.FlightModel.Math.Vec3(85, 120, 500),
            new IronSkies.FlightModel.Math.Vec3(-135, 10, 0));

        void RunLoad(int batches, int frames, double[]? timings)
        {
            long allocated = GC.GetAllocatedBytesForCurrentThread();
            for (int n = 0; n < batches; n++)
            {
                long then = Stopwatch.GetTimestamp();
                double t = n * dt;
                var frame = new SpitfireAudioFrameState(
                    Rpm: 2750, Load: 0.85, ManifoldInHg: 52, SpeedMs: 165, AltitudeM: 3500,
                    DensityKgM3: 0.86, Mach: 0.52, CriticalMach: 0.70, LoadFactorG: 4.5,
                    DynamicPressurePa: 11700, BuffetIntensity: 0.45, EngineDamage: 0.38,
                    FireIntensity: 0.15, CoolantC: 115, Burning: true, Feathered: false,
                    EngineSeized: false, OnGround: false, CockpitView: (n & 1) == 0,
                    CanopyOpenFraction: 0.35, GearPosition: 0.5 + 0.002 * (n % 50),
                    FlapPosition: 0.4 + 0.002 * (n % 50), ShiftAltitudeM: 3650,
                    AircraftPos: new IronSkies.FlightModel.Math.Vec3(0, t * 140, 3500),
                    AircraftVel: new IronSkies.FlightModel.Math.Vec3(0, 140, 0),
                    ListenerPos: new IronSkies.FlightModel.Math.Vec3(28, 120, 3500),
                    ListenerVel: IronSkies.FlightModel.Math.Vec3.Zero,
                    ListenerRight: new IronSkies.FlightModel.Math.Vec3(1, 0, 0));
                ss.SetState(frame, dt);
                for (int r = 0; r < SpitfireSoundscapeSynth.MaxRemoteVoices; r++)
                    ss.SetRemoteAircraft(r, remote, frame, dt);
                if (n % 6 == 0)
                    ss.TriggerGunShot(SpitfireAudioMath.GunCalibre.Hispano20mm, -0.35);
                if (n % 5 == 0)
                    ss.TriggerGunShot(SpitfireAudioMath.GunCalibre.Browning50, +0.50);
                if (n % 40 == 0)
                    ss.TriggerAirframeHit(0.6);
                for (int i = 0; i < frames; i++)
                {
                    ss.Next(out float l, out float r);
                    sum += l + r;
                }
                if (timings is not null)
                    timings[n] = Stopwatch.GetElapsedTime(then).TotalMilliseconds;
            }
            if (timings is not null && GC.GetAllocatedBytesForCurrentThread() != allocated)
                throw new InvalidOperationException("SpitfireSoundscapeSynth allocated memory in hot loop.");
        }

        RunLoad(300, block, null);
        ss.ResetMeter();
        RunLoad(ms.Length, block, ms);
        RunLoad(refill.Length, 4096, refill);
        Array.Sort(ms);
        Array.Sort(refill);
        var m = ss.Meter;
        Console.WriteLine($"spitfire-mk9-soundscape (full load + guns + hits + 4 remotes): "
            + $"735 samples p50={ms[ms.Length / 2]:F3} ms p95={ms[ms.Length * 95 / 100]:F3} ms; "
            + $"4096 samples p95={refill[refill.Length * 95 / 100]:F3} ms; "
            + $"peak={m.MasterPeak:F4} ({m.MasterPeakDbfs:F2} dBFS) clipped={m.ClippedSamples}; allocated=0 B; checksum={sum:F3}");
        return 0;
    }
    case ["detonation", var output]:
    {
        RenderDetonationMatrix(output);
        return 0;
    }
    case ["audit-sfx", var output]:
    {
        RenderSfxAudit(output);
        return 0;
    }
    default:
        Console.Error.WriteLine("From the repo root: dotnet run -c Release --project tools/audio -- "
            + "render OUT [--engine-roar-off] | tone ID PREFIX RPM LOAD SPEED_M_S ALT_M | bench [--engine-roar-off] | bench-soundscape | detonation OUT | audit-sfx OUT");
        return 2;
}

(EngineSoundData?[], AircraftDefinition) Read(string id)
{
    string dir = Path.Combine(roster, id);
    string json = File.ReadAllText(Path.Combine(dir, "aircraft.json"));
    var aircraft = AircraftLoader.Parse(json, File.ReadAllText(Path.Combine(dir, "aero.csv")));
    var data = EngineSoundData.Parse(json, aircraft.EngineCount);
    if (data.Any(item => item is null))
        throw new InvalidDataException($"{id}: no engineSound authored for at least one engine.");
    return (data, aircraft);
}

static EngineSynth Create(EngineSoundData?[] data, AircraftDefinition aircraft, bool roarEnabled = true) =>
    new(data, aircraft.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
        aircraft.EngineUnits.Select(e => Math.Clamp(e.PositionBody.Y / 13, -0.55, 0.55)).ToArray(),
        aircraft.EngineUnits.Select(e => e.MaxRpm).ToArray(), roarEnabled);

static void Set(EngineSynth synth, AircraftDefinition aircraft, double rpm, double load, double speed, double altitude)
{
    synth.SetEnvironment(speed, false, dt);
    for (int j = 0; j < aircraft.EngineCount; j++)
        synth.SetEngine(j, Input(aircraft.EngineUnits[j], rpm, load), speed, altitude, dt);
}

static EngineSoundInput Input(EngineDefinition engine, double rpm, double load)
{
    double maxMap = Math.Max(engine.MaxManifoldPressureInHg, engine.TakeoffManifoldPressureInHg);
    return new(rpm, load, ManifoldInHg: engine.IsJet ? 0 : 12 + (maxMap - 12) * load);
}

static double Number(string text) => double.Parse(text, CultureInfo.InvariantCulture);
static double Wrap(double phase) => phase - Math.Floor(phase);
static double Sin(double phase) => Math.Sin(Math.Tau * phase);
static double Ease(double t, double a, double b)
{
    double x = Math.Clamp((t - a) / (b - a), 0, 1);
    return x * x * (3 - 2 * x);
}

static void RenderDetonationMatrix(string outputDir)
{
    Directory.CreateDirectory(outputDir);
    int detRate = DetonationAudioSynth.Rate;
    const double leadInSec = 0.05;
    int leadInFrames = (int)Math.Round(leadInSec * detRate);
    Console.WriteLine($"Rendering detonation acoustic matrix at {detRate} Hz -> {outputDir}");

    var sc50 = new DetonationEvent(Vec3.Zero, 10.0, 25.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Aluminized, ImpactMediumKind.SoilGrass);
    var gp500 = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass);
    var hc4000 = new DetonationEvent(Vec3.Zero, 42.0, 1360.0, WarheadClass.HighCapacity, ExplosiveFillerKind.Amatol, ImpactMediumKind.SoilGrass);
    var gp500Water = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.Water);
    var gp500Urban = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.UrbanStructure);
    var gp500Buried = new DetonationEvent(Vec3.Zero, 15.0, 68.0, WarheadClass.GeneralPurpose, ExplosiveFillerKind.Tnt, ImpactMediumKind.SoilGrass, IsBuriedOrInterior: true);
    var fuelTank = new DetonationEvent(Vec3.Zero, 12.0, 0.0, WarheadClass.FuelTank, ExplosiveFillerKind.HydrocarbonFuel, ImpactMediumKind.SoilGrass, FuelMassKg: 180.0, EventKind: DetonationEventKind.FuelDeflagration);
    var thermite = new DetonationEvent(Vec3.Zero, 8.0, 0.0, WarheadClass.IncendiaryThermite, ExplosiveFillerKind.ThermiteMagnesium, ImpactMediumKind.SoilGrass);

    RenderSingle("sc50-150m.wav", sc50, 150.0, 0.0, false, 1.0, 4.5);
    RenderSingle("gp500-80m.wav", gp500, 80.0, 0.0, false, 1.0, 4.5);
    RenderSingle("gp500-300m.wav", gp500, 300.0, 0.0, false, 1.0, 4.5);
    RenderSingle("gp500-1000m.wav", gp500, 1000.0, 0.0, false, 1.0, 5.0);
    RenderSingle("gp500-3500m.wav", gp500, 3500.0, 0.0, false, 1.0, 5.5);
    RenderSingle("gp500-300m-cockpit-closed.wav", gp500, 300.0, 0.0, true, 0.0, 4.5);
    RenderSingle("gp500-300m-cockpit-open.wav", gp500, 300.0, 0.0, true, 1.0, 4.5);
    RenderSingle("hc4000-300m.wav", hc4000, 300.0, 0.0, false, 1.0, 6.5);
    RenderSingle("hc4000-1500m.wav", hc4000, 1500.0, 0.0, false, 1.0, 6.5);
    RenderSingle("gp500-250m-water.wav", gp500Water, 250.0, 0.0, false, 1.0, 5.5);
    RenderSingle("gp500-250m-urban.wav", gp500Urban, 250.0, 0.0, false, 1.0, 5.0);
    RenderSingle("gp500-250m-buried.wav", gp500Buried, 250.0, 0.0, false, 1.0, 4.5);
    RenderSingle("fuel-200m.wav", fuelTank, 200.0, 0.0, false, 1.0, 5.0);
    RenderSingle("thermite-200m.wav", thermite, 200.0, 0.0, false, 1.0, 4.5);
    RenderStick12("stick12-350m.wav", gp500);

    void RenderSingle(string name, DetonationEvent evt, double distM, double panOffset, bool cockpit, double canopyOpen, double durationSec)
    {
        var synth = new DetonationAudioSynth();
        synth.SetListenerContext(cockpit, canopyOpen);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);
        Vec3 rel = new Vec3(distM * panOffset, 0.0, distM * Math.Sqrt(Math.Max(0.0, 1.0 - panOffset * panOffset)));
        double delaySec = synth.Trigger(in evt, in profile, rel, Vec3.UnitX);
        int skipFrames = delaySec > 0.0 ? (int)Math.Floor(delaySec * detRate) : 0;
        for (int i = 0; i < skipFrames; i++)
            synth.Next(out _, out _);

        int totalFrames = (int)Math.Round(durationSec * detRate);
        using var wav = new WaveFile(Path.Combine(outputDir, name), totalFrames, detRate);
        for (int i = 0; i < leadInFrames && i < totalFrames; i++)
            wav.Frame(0.0f, 0.0f);
        for (int i = leadInFrames; i < totalFrames; i++)
        {
            synth.Next(out float l, out float r);
            wav.Frame(l, r);
        }
        Console.WriteLine($"  {name} (delay_skipped={delaySec:F3}s, dur={durationSec:F1}s)");
    }

    void RenderStick12(string name, DetonationEvent evt)
    {
        const int count = 12;
        const double cadenceSec = 0.42;
        const double recordSec = 7.5;
        var synth = new DetonationAudioSynth();
        synth.SetListenerContext(false, 1.0);
        DetonationFxProfile profile = DetonationFxModel.Compute(in evt, 0.65);

        var rels = new Vec3[count];
        var delays = new double[count];
        double maxDelay = 0.0;
        for (int k = 0; k < count; k++)
        {
            double frac = k / (double)(count - 1);
            double dist = 280.0 + 170.0 * frac;
            double pan = -0.80 + 1.60 * frac;
            rels[k] = new Vec3(dist * pan, 0.0, dist * Math.Sqrt(Math.Max(0.0, 1.0 - pan * pan)));
            delays[k] = dist / DetonationAudioSynth.SpeedOfSoundMs;
            if (delays[k] > maxDelay) maxDelay = delays[k];
        }

        int[] triggerFrame = new int[count];
        for (int k = 0; k < count; k++)
        {
            double tArr = maxDelay + leadInSec + k * cadenceSec;
            double tTrig = Math.Max(0.0, tArr - delays[k]);
            triggerFrame[k] = (int)Math.Round(tTrig * detRate);
        }

        int startRecordFrame = (int)Math.Round(maxDelay * detRate);
        int recordFrames = (int)Math.Round(recordSec * detRate);
        int totalSimFrames = startRecordFrame + recordFrames;
        using var wav = new WaveFile(Path.Combine(outputDir, name), recordFrames, detRate);
        for (int frame = 0; frame < totalSimFrames; frame++)
        {
            for (int k = 0; k < count; k++)
            {
                if (triggerFrame[k] == frame)
                    synth.Trigger(in evt, in profile, rels[k], Vec3.UnitX);
            }
            synth.Next(out float l, out float r);
            if (frame >= startRecordFrame)
                wav.Frame(l, r);
        }
        Console.WriteLine($"  {name} (12x bombs, cadence={cadenceSec:F2}s, dur={recordSec:F1}s)");
    }
}

void RenderSfxAudit(string outputDir)
{
    Directory.CreateDirectory(outputDir);
    var (data, aircraft) = Read("spitfire-mk9");
    var profile = SpitfireAudioMath.BuildFleetProfile(aircraft, data);
    var silentCockpit = new SpitfireAudioFrameState(
        Rpm: 0, Load: 0, ManifoldInHg: 12, SpeedMs: 0, AltitudeM: 500, DensityKgM3: 1.167,
        Mach: 0, CriticalMach: 0.70, LoadFactorG: 1.0, DynamicPressurePa: 0, BuffetIntensity: 0,
        EngineDamage: 0, FireIntensity: 0, CoolantC: 80, Burning: false, Feathered: false,
        EngineSeized: false, OnGround: false, CockpitView: true, CanopyOpenFraction: 0.0,
        GearPosition: 0, FlapPosition: 0, ShiftAltitudeM: 3650,
        AircraftPos: Vec3.Zero, AircraftVel: Vec3.Zero, ListenerPos: Vec3.Zero,
        ListenerVel: Vec3.Zero, ListenerRight: Vec3.UnitX);

    // 1. Full 7-caliber weapons burst ladder: 7.7 -> 12.7 -> 15 -> 20 -> 23 -> 30 -> 37 mm (cockpit & exterior)
    foreach (bool cockpit in new[] { true, false })
    {
        var ss = new SpitfireSoundscapeSynth(
            data,
            aircraft.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            aircraft.EngineUnits.Select(e => Math.Clamp(e.PositionBody.Y / 13, -0.55, 0.55)).ToArray(),
            aircraft.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            in profile,
            roarEnabled: true);
        var frame = silentCockpit with { CockpitView = cockpit, CanopyOpenFraction = cockpit ? 0.0 : 1.0 };
        for (int b = 0; b < 20; b++)
        {
            ss.SetState(frame, dt);
            for (int i = 0; i < block; i++) ss.Next(out _, out _);
        }

        int totalSec = 14;
        int totalFrames = rate * totalSec;
        string suffix = cockpit ? "cockpit" : "exterior";
        using var wav = new WaveFile(Path.Combine(outputDir, $"weapons-ladder-{suffix}.wav"), totalFrames);
        var stages = new (double Start, double End, double Period, SpitfireAudioMath.GunCalibre Cal, double CalMm)[]
        {
            (0.20, 1.35, 0.060, SpitfireAudioMath.GunCalibre.Browning303, 7.7),
            (2.20, 3.35, 0.080, SpitfireAudioMath.GunCalibre.Browning50, 12.7),
            (4.20, 5.35, 0.095, SpitfireAudioMath.GunCalibre.Hispano20mm, 15.0),
            (6.20, 7.35, 0.115, SpitfireAudioMath.GunCalibre.Hispano20mm, 20.0),
            (8.20, 9.35, 0.135, SpitfireAudioMath.GunCalibre.Hispano20mm, 23.0),
            (10.20, 11.40, 0.175, SpitfireAudioMath.GunCalibre.Cannon30mm, 30.0),
            (12.20, 13.50, 0.360, SpitfireAudioMath.GunCalibre.Cannon30mm, 37.0),
        };
        double[] nextShot = stages.Select(s => s.Start).ToArray();
        for (int offset = 0; offset < totalFrames; offset += block)
        {
            double t = offset / (double)rate;
            ss.SetState(frame, dt);
            for (int s = 0; s < stages.Length; s++)
            {
                if (t >= stages[s].Start && t <= stages[s].End && t >= nextShot[s])
                {
                    ss.TriggerGunShot(stages[s].Cal, (s & 1) == 0 ? -0.25 : 0.25, 1.0, stages[s].CalMm);
                    nextShot[s] += stages[s].Period;
                }
            }
            int n = Math.Min(block, totalFrames - offset);
            for (int i = 0; i < n; i++)
            {
                ss.Next(out float l, out float r);
                wav.Frame(l, r);
            }
        }
        Console.WriteLine($"  weapons-ladder-{suffix}.wav");
    }

    // 1b. Defensive bomber turret ladder via CrewStationAudio (7.7 -> 12.7 -> 20 mm)
    {
        var crew = new CrewStationAudio();
        crew.SetAcoustics(inInteriorStation: true, isOpenSlipstream: false, stationBodyX: -3.0f, stationBodyY: 0.0f, iasMs: 0.0f);
        int totalFrames = rate * 6;
        using var wav = new WaveFile(Path.Combine(outputDir, "turret-ladder.wav"), totalFrames);
        var stages = new (double Start, double End, double Period, float CalMm)[]
        {
            (0.20, 1.35, 0.065, 7.7f),
            (2.20, 3.35, 0.085, 12.7f),
            (4.20, 5.40, 0.125, 20.0f),
        };
        double[] nextShot = stages.Select(s => s.Start).ToArray();
        for (int offset = 0; offset < totalFrames; offset += block)
        {
            double t = offset / (double)rate;
            for (int s = 0; s < stages.Length; s++)
            {
                if (t >= stages[s].Start && t <= stages[s].End && t >= nextShot[s])
                {
                    crew.PlayCue(GunnerAudioCue.BreechShot, stages[s].CalMm, 0.0f);
                    nextShot[s] += stages[s].Period;
                }
            }
            int n = Math.Min(block, totalFrames - offset);
            for (int i = 0; i < n; i++)
            {
                float l = 0f, r = 0f;
                crew.ProcessSample(ref l, ref r);
                wav.Frame(l, r);
            }
        }
        Console.WriteLine("  turret-ladder.wav");
    }

    // 2. Typed physical airframe damage showcase (all 9 DamageImpactKind voices + flak airburst + shrapnel)
    {
        var ss = new SpitfireSoundscapeSynth(
            data,
            aircraft.EngineUnits.Select(e => e.PropellerDiameterM).ToArray(),
            aircraft.EngineUnits.Select(e => Math.Clamp(e.PositionBody.Y / 13, -0.55, 0.55)).ToArray(),
            aircraft.EngineUnits.Select(e => e.MaxRpm).ToArray(),
            in profile,
            roarEnabled: true);
        var aaa = new AaaAudioSynth();
        aaa.SetListenerContext(cockpitView: true, canopyOpenFraction: 0.0);
        for (int b = 0; b < 20; b++)
        {
            ss.SetState(silentCockpit, dt);
            for (int i = 0; i < block; i++) ss.Next(out _, out _);
        }

        var kinds = new (double TimeSec, SpitfireAudioMath.DamageImpactKind Kind, double BodyY, double Strength, string Label)[]
        {
            (0.25, SpitfireAudioMath.DamageImpactKind.LightBulletHit, -0.5, 1.0, "light-7.7mm"),
            (0.55, SpitfireAudioMath.DamageImpactKind.LightBulletHit, +0.4, 0.9, "light-7.7mm-2"),
            (1.15, SpitfireAudioMath.DamageImpactKind.HeavyBulletHit, -0.4, 1.0, "heavy-12.7mm"),
            (1.55, SpitfireAudioMath.DamageImpactKind.HeavyBulletHit, +0.5, 1.0, "heavy-12.7mm-2"),
            (2.25, SpitfireAudioMath.DamageImpactKind.CannonShellHit, -0.3, 1.1, "cannon-20-30mm"),
            (3.25, SpitfireAudioMath.DamageImpactKind.ExplosionBlast, 0.0, 1.15, "explosion-blast"),
            (4.35, SpitfireAudioMath.DamageImpactKind.FlakShrapnel, +0.3, 1.05, "flak-shrapnel"),
            (5.35, SpitfireAudioMath.DamageImpactKind.GroundCrunch, 0.0, 1.1, "ground-crunch"),
            (6.45, SpitfireAudioMath.DamageImpactKind.WaterSmash, 0.0, 1.1, "water-smash"),
            (7.55, SpitfireAudioMath.DamageImpactKind.FuelUllageBlast, 0.0, 1.15, "fuel-ullage"),
            (8.65, SpitfireAudioMath.DamageImpactKind.AmmoCookOffPop, -0.2, 1.0, "ammo-cookoff"),
        };

        int totalFrames = rate * 12;
        using var wav = new WaveFile(Path.Combine(outputDir, "damage-typed-all9.wav"), totalFrames);
        int nextIdx = 0;
        bool flakComboFired = false;
        for (int offset = 0; offset < totalFrames; offset += block)
        {
            double t = offset / (double)rate;
            ss.SetState(silentCockpit, dt);
            while (nextIdx < kinds.Length && t >= kinds[nextIdx].TimeSec)
            {
                var k = kinds[nextIdx++];
                ss.TriggerDamageImpact(k.Kind, k.BodyY, k.Strength);
            }
            // At 9.80 s: realistic 88 mm flak burst + dry shrapnel + cabin blast shock (ZERO ding!)
            if (!flakComboFired && t >= 9.80)
            {
                flakComboFired = true;
                aaa.TriggerAirburst(new Vec3(18.0, 0.0, 8.0), Vec3.UnitX, 88.0);
                aaa.TriggerShrapnelPing(4, 0.35, 0.3);
                ss.TriggerDamageImpact(SpitfireAudioMath.DamageImpactKind.ExplosionBlast, 0.25, 1.0);
            }
            int n = Math.Min(block, totalFrames - offset);
            for (int i = 0; i < n; i++)
            {
                ss.Next(out float l, out float r);
                aaa.Next(out float al, out float ar);
                wav.Frame(Math.Clamp(l + al, -1f, 1f), Math.Clamp(r + ar, -1f, 1f));
            }
        }
        Console.WriteLine("  damage-typed-all9.wav");
    }
}

sealed class WaveFile : IDisposable
{
    private readonly BinaryWriter _file;

    public WaveFile(string path, int frames, int sampleRate = EngineSynth.Rate)
    {
        _file = new BinaryWriter(File.Create(path));
        _file.Write("RIFF"u8);
        _file.Write(36 + frames * 4);
        _file.Write("WAVEfmt "u8);
        _file.Write(16);
        _file.Write((short)1);
        _file.Write((short)2);
        _file.Write(sampleRate);
        _file.Write(sampleRate * 4);
        _file.Write((short)4);
        _file.Write((short)16);
        _file.Write("data"u8);
        _file.Write(frames * 4);
    }

    public void Frame(float left, float right)
    {
        _file.Write((short)Math.Round(Math.Clamp(left, -1, 1) * short.MaxValue));
        _file.Write((short)Math.Round(Math.Clamp(right, -1, 1) * short.MaxValue));
    }

    public void Dispose() => _file.Dispose();
}
