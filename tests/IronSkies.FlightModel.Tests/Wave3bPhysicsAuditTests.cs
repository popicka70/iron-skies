using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Propulsion;
using IronSkies.FlightModel.World;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Regression suite for Wave 3B aircraft physics, jet/rocket thermal stability,
/// single-player mission spawn speed trimming, HUD gauge semantics, rocket audio,
/// and defensive gunner geometry.
/// </summary>
public sealed class Wave3bPhysicsAuditTests
{
    private const double Dt = 1.0 / 120.0;

    private static readonly string[] Wave3bIds =
    {
        "bf109-f2",
        "spitfire-mk2a",
        "hurricane-mk2b",
        "wellington-bx",
        "ho229-v3",
        "me163-b1a",
    };

    private static readonly SingleMissionScenarioId[] AirborneCombatScenarios =
    {
        SingleMissionScenarioId.FreeFlight,
        SingleMissionScenarioId.BomberIntercept,
        SingleMissionScenarioId.FighterSweep,
        SingleMissionScenarioId.Duel,
        SingleMissionScenarioId.Strike,
    };

    private static string AircraftRootDir => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static AircraftDefinition LoadAircraft(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRootDir, id));

    private static string[] AllAircraftIds()
    {
        var ids = new List<string>();
        foreach (string dir in Directory.GetDirectories(AircraftRootDir))
        {
            if (File.Exists(Path.Combine(dir, "aircraft.json")))
                ids.Add(Path.GetFileName(dir));
        }
        ids.Sort(StringComparer.Ordinal);
        return ids.ToArray();
    }

    private static Controls TrimmedControls(AirborneTrimResult trim, double? throttleOverride = null) =>
        new(
            Elevator: 0.0,
            Aileron: 0.0,
            Rudder: 0.0,
            Throttle: throttleOverride ?? trim.Throttle,
            Flaps: 0.0,
            GearDown: 0.0,
            Radiator: 0.5,
            Brake: 0.0,
            TrimElevator: trim.TrimElevator,
            TrimAileron: trim.TrimAileron,
            TrimRudder: trim.TrimRudder,
            Mixture: 0.85);

    [Fact]
    public void Ho229AndAllJets_SingleMissionAirborneSpawn_NoFlameoutNoInstantOverheat()
    {
        string[] jetIds = { "ho229-v3", "me262-a1a", "ar234-b2" };
        foreach (string id in jetIds)
        {
            AircraftDefinition def = LoadAircraft(id);
            foreach (SingleMissionScenarioId scenarioId in AirborneCombatScenarios)
            {
                SingleMissionScenarioSpec scenario = SingleMissionScenarioModel.Get(scenarioId);
                double spawnSpeed = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(scenario, def);
                double spawnAlt = scenario.AltitudeAglMeters > 0.0 ? scenario.AltitudeAglMeters : 600.0;

                var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, spawnAlt, spawnSpeed, 0.0));
                AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
                    sim, 0.0, spawnSpeed, 0.0, 0.0, 0.0, 0.85, 0.5);
                var gauges = new HudEngineGaugeModel(def);
                Controls ctrl = TrimmedControls(trim);

                // First 10 seconds of trimmed single-player mission flight must never flame out or overheat.
                for (int step = 0; step < 1200; step++)
                {
                    sim.Step(ctrl, Dt);
                    gauges.Update(sim, in ctrl);
                    Assert.False(gauges.IsOverheating, $"{id} {scenario.Key} overheated at t={step * Dt:F2}s (EGT={gauges.MaxEgtC:F1}C)");
                    Assert.Equal(0, gauges.FlamedOutEngineCount);
                    Assert.Equal(0, gauges.FailedEngineCount);
                    for (int e = 0; e < sim.EngineCount; e++)
                    {
                        Assert.True(sim.EngineRpmAt(e) >= 5800.0,
                            $"{id} {scenario.Key} engine {e} RPM dropped to {sim.EngineRpmAt(e):F0} at t={step * Dt:F2}s (spawnSpeed={spawnSpeed:F0} m/s)");
                    }
                }
            }
        }
    }

    [Fact]
    public void Ho229_TakeoffRollAtFullThrottle_DoesNotInstantOverheat()
    {
        AircraftDefinition def = LoadAircraft("ho229-v3");
        var sim = new AircraftSimulator(def, AircraftState.CreateOnGround(def, 0.0));
        var gauges = new HudEngineGaugeModel(def);
        var ctrl = new Controls(Throttle: 1.0, GearDown: 1.0, Radiator: 0.5, Mixture: 0.85);

        // 15 seconds of full-throttle spool-up and takeoff roll must stay strictly below overheat limit.
        for (int step = 0; step < 1800; step++)
        {
            sim.Step(ctrl, Dt);
            gauges.Update(sim, in ctrl);
            Assert.False(gauges.IsOverheating, $"ho229-v3 overheated during takeoff roll at t={step * Dt:F2}s (EGT={gauges.MaxEgtC:F1}C)");
            Assert.Equal(0, gauges.FailedEngineCount);
        }
    }

    [Fact]
    public void Ho229_SustainedFullThrottle_OverheatsAfterGraceAndEventuallySeizes()
    {
        AircraftDefinition def = LoadAircraft("ho229-v3");
        double spawnSpeed = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(
            SingleMissionScenarioModel.Get(SingleMissionScenarioId.FreeFlight), def);
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1000.0, spawnSpeed, 0.0));
        AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
            sim, 0.0, spawnSpeed, 0.0, 0.0, 0.0, 0.85, 0.5);
        var gauges = new HudEngineGaugeModel(def);
        Controls ctrl = TrimmedControls(trim, throttleOverride: 1.0);

        double firstOverheatSec = -1.0;
        double firstSeizeSec = -1.0;
        for (int step = 0; step < 100 * 120; step++)
        {
            sim.Step(ctrl, Dt);
            gauges.Update(sim, in ctrl);
            double t = (step + 1) * Dt;
            if (firstOverheatSec < 0 && gauges.IsOverheating) firstOverheatSec = t;
            if (firstSeizeSec < 0 && sim.EngineFailedAt(0))
            {
                firstSeizeSec = t;
                break;
            }
        }

        Assert.InRange(firstOverheatSec, 8.0, 25.0);
        Assert.InRange(firstSeizeSec, 65.0, 90.0);
    }

    [Fact]
    public void JetFlameout_DoesNotSetIsOverheatingBanner()
    {
        AircraftDefinition def = LoadAircraft("ho229-v3");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1000.0, 180.0, 0.0));
        var gauges = new HudEngineGaugeModel(def);

        // Slam throttle from idle to 100% below 6000 RPM to induce compressor-stall flameout.
        var idle = new Controls(Throttle: 0.0);
        for (int i = 0; i < 600; i++)
            sim.Step(idle, Dt);
        var slam = new Controls(Throttle: 1.0);
        for (int i = 0; i < 12; i++)
            sim.Step(slam, Dt);

        gauges.Update(sim, in slam);
        Assert.True(gauges.FlamedOutEngineCount > 0, "Expected compressor-stall flameout on throttle slam");
        Assert.Equal(GaugeBand.Danger, gauges.WorstEgtBand);
        Assert.False(gauges.IsOverheating, "Cold jet flameout must NOT trigger ENGINE OVERHEAT");
    }

    [Fact]
    public void All33Aircraft_Sustained90PercentThrottle_NoOverheatNoFailure()
    {
        string[] ids = AllAircraftIds();
        Assert.True(ids.Length >= 33, $"Expected >= 33 aircraft, found {ids.Length}");

        SingleMissionScenarioSpec freeFlight = SingleMissionScenarioModel.Get(SingleMissionScenarioId.FreeFlight);
        foreach (string id in ids)
        {
            AircraftDefinition def = LoadAircraft(id);
            double spawnSpeed = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(freeFlight, def);
            var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, spawnSpeed, 0.0));
            AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
                sim, 0.0, spawnSpeed, 0.0, 0.0, 0.0, 0.85, 0.5);
            var gauges = new HudEngineGaugeModel(def);
            Controls ctrl = TrimmedControls(trim, throttleOverride: 0.90);

            // 180 seconds at 90% combat/cruise power must remain thermally sustainable across the entire fleet.
            for (int step = 0; step < 180 * 120; step++)
            {
                sim.Step(ctrl, Dt);
                if ((step & 15) == 0)
                {
                    gauges.Update(sim, in ctrl);
                    Assert.False(gauges.IsOverheating, $"{id} overheated at 90% throttle at t={step * Dt:F1}s");
                    Assert.True(
                        gauges.FailedEngineCount == 0,
                        $"{id} failed engine at t={step * Dt:F1}s (z={sim.State.Position.Z:F1}m v={sim.Telemetry.SpeedMs:F1}m/s coolant={sim.EngineCoolantAt(0):F1}C oil={sim.EngineOilAt(0):F1}C crash={sim.Crashed}/{sim.CrashCause})");
                }
            }
        }
    }

    [Fact]
    public void All6Wave3bAircraft_AllAirborneScenarios_TrimWithoutSaturationOrFailure()
    {
        foreach (string id in Wave3bIds)
        {
            AircraftDefinition def = LoadAircraft(id);
            foreach (SingleMissionScenarioId scenarioId in AirborneCombatScenarios)
            {
                SingleMissionScenarioSpec scenario = SingleMissionScenarioModel.Get(scenarioId);
                double spawnSpeed = SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs(scenario, def);
                double spawnAlt = scenario.AltitudeAglMeters > 0.0 ? scenario.AltitudeAglMeters : 600.0;

                var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, spawnAlt, spawnSpeed, 0.0));
                AirborneTrimResult trim = AirborneSpawnTrimmer.SolveAndSettle(
                    sim, 0.0, spawnSpeed, 0.0, 0.0, 0.0, 0.85, 0.5);
                var gauges = new HudEngineGaugeModel(def);
                Controls ctrl = TrimmedControls(trim);
                sim.Step(ctrl, Dt);
                gauges.Update(sim, in ctrl);

                Assert.False(gauges.IsOverheating, $"{id} {scenario.Key} overheated on spawn");
                Assert.Equal(0, gauges.FailedEngineCount);
                Assert.Equal(0, gauges.FlamedOutEngineCount);
                Assert.True(trim.Throttle <= 0.92, $"{id} {scenario.Key} trim throttle saturated at {trim.Throttle:F2} (spawnSpeed={spawnSpeed:F1} m/s)");
            }
        }
    }

    [Fact]
    public void Me163_RocketGaugeAndAudio_ProduceStrongRoarWithoutJetWhineOrEgtOverheat()
    {
        AircraftDefinition def = LoadAircraft("me163-b1a");
        var sim = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 2000.0, 175.0, 0.0));
        var gauges = new HudEngineGaugeModel(def);
        var ctrl = new Controls(Throttle: 0.90, Mixture: 0.85);
        for (int i = 0; i < 360; i++)
            sim.Step(ctrl, Dt);
        gauges.Update(sim, in ctrl);

        Assert.True(gauges.HasJetEngines);
        Assert.True(gauges.HasRocketEngines);
        Assert.Equal(0.0, gauges.EgtMaxLimitC);
        Assert.False(gauges.IsOverheating);
        Assert.True(gauges.PrimaryRpm > 80.0);

        // SpitfireAudioMath profile & jet/rocket acoustics
        SpitfireAudioMath.FleetSoundscapeProfile profile = SpitfireAudioMath.BuildFleetProfile(def);
        Assert.True(profile.IsJet);
        Assert.True(profile.IsRocket);
        Assert.Equal(100.0, profile.JetRatedRpm);
        SpitfireAudioMath.JetAcousticParams acoustics = SpitfireAudioMath.ComputeJetAcousticParams(
            rpm: 90.0, load: 0.9, burning: true, engineDamage: 0.0, dopplerRatio: 1.0, in profile);
        Assert.Equal(0.0, acoustics.CompressorWhineGain);
        Assert.True(acoustics.EffluxRoarGain >= 0.30, $"Expected rocket roar >= 0.30, got {acoustics.EffluxRoarGain:F3}");

        // EngineSynth rocket loudness at 90% chamber thrust (previously attenuated by 4x due to _rpm / 400).
        string json = File.ReadAllText(Path.Combine(AircraftRootDir, "me163-b1a", "aircraft.json"));
        EngineSoundData?[] soundData = EngineSoundData.Parse(json, def.EngineCount);
        var synth = new EngineSynth(soundData, [0.0], [0.0], [100.0]);
        const int block = EngineSynth.Rate / 60;
        const double blockDt = block / (double)EngineSynth.Rate;
        double sumSq = 0.0;
        int samples = 0;
        for (int frame = 0; frame < 30; frame++)
        {
            synth.SetEnvironment(175.0, cockpit: false, blockDt);
            synth.SetEngine(0, new EngineSoundInput(90.0, 0.9, Burning: true), 175.0, 2000.0, blockDt);
            for (int i = 0; i < block; i++)
            {
                synth.Next(out float l, out float _);
                if (frame >= 10)
                {
                    sumSq += l * (double)l;
                    samples++;
                }
            }
        }
        double rms = System.Math.Sqrt(sumSq / samples);
        Assert.True(rms >= 0.08, $"Me 163 rocket EngineSynth RMS too quiet: {rms:F4}");
    }

    [Fact]
    public void Wellington_TailTurretPivot_LiesInsideAirframeLengthBounds()
    {
        string path = Path.Combine(AircraftRootDir, "wellington-bx", "gunners.json");
        using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(path));
        bool foundTail = false;
        foreach (JsonElement station in doc.RootElement.GetProperty("mounts").EnumerateArray())
        {
            if (station.GetProperty("name").GetString() == "tail")
            {
                foundTail = true;
                double pivotX = station.GetProperty("pivot")[0].GetDouble();
                Assert.True(pivotX >= -8.76, $"Wellington tail turret pivotX={pivotX:F2} protrudes past GLB aft bound -8.76 m");
            }
        }
        Assert.True(foundTail, "Wellington gunners.json must define a tail turret station");
    }

    [Fact]
    public void Ho229AndMe163_StepAndHudUpdate_AreDeterministicAndZeroAlloc()
    {
        foreach (string id in new[] { "ho229-v3", "me163-b1a" })
        {
            AircraftDefinition def = LoadAircraft(id);
            var simA = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 180.0, 0.0));
            var simB = new AircraftSimulator(def, AircraftState.CreateAirborne(def, 1500.0, 180.0, 0.0));
            var gauges = new HudEngineGaugeModel(def);
            var ctrl = new Controls(Elevator: -0.02, Aileron: 0.05, Throttle: 0.85);

            // Warm up JIT
            for (int i = 0; i < 10; i++)
            {
                simA.Step(ctrl, Dt);
                simB.Step(ctrl, Dt);
                gauges.Update(simA, in ctrl);
            }

            int steps = 0;
            Assert.Equal(0L, AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 240; i++, steps++)
                {
                    simA.Step(ctrl, Dt);
                    gauges.Update(simA, in ctrl);
                }
            }));

            for (int i = 0; i < steps; i++)
                simB.Step(ctrl, Dt);

            var gaugesB = new HudEngineGaugeModel(def);
            gaugesB.Update(simB, in ctrl);

            Assert.Equal(simA.State.StateHash(), simB.State.StateHash());
            Assert.Equal(simA.EngineRpmAt(0), simB.EngineRpmAt(0));
            Assert.Equal(gauges.MaxEgtC, gaugesB.MaxEgtC);
        }
    }
}
