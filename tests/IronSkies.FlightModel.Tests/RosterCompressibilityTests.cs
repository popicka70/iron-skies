using System.Text.Json;
using System.Text.Json.Nodes;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 remaining work #1: full-roster compressibility and buffet validation across
/// all 26 flyable aircraft under <c>game/assets/aircraft/*/aircraft.json</c>.
/// </summary>
public sealed class RosterCompressibilityTests
{
    private const double Dt = 1.0 / 240.0;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IReadOnlyList<(string Id, AircraftDefinition Def)> LoadRoster()
    {
        var list = new List<(string, AircraftDefinition)>();
        foreach (string dir in Directory.GetDirectories(AircraftRoot).OrderBy(d => d, StringComparer.Ordinal))
        {
            string jsonPath = Path.Combine(dir, "aircraft.json");
            if (!File.Exists(jsonPath))
            {
                continue;
            }

            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            list.Add((def.Id, def));
        }

        return list;
    }

    private static AircraftDefinition LoadOne(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    private static AircraftDefinition LoadWithoutCompressibilityAndBuffet(string id)
    {
        string dir = Path.Combine(AircraftRoot, id);
        JsonObject root = JsonNode.Parse(File.ReadAllText(Path.Combine(dir, "aircraft.json")))!.AsObject();
        string? aeroRel = root["aeroTable"]?.GetValue<string>();
        string? csv = string.IsNullOrWhiteSpace(aeroRel) ? null : File.ReadAllText(Path.Combine(dir, aeroRel));

        root.Remove("criticalMach");
        root.Remove("waveDragFactor");
        root.Remove("machTuckFactor");
        root.Remove("buffetStrength");
        root.Remove("buffetOnsetMarginDeg");
        root.Remove("wingDropStrength");
        root.Remove("wingDropBias");
        root.Remove("wingDropBetaScaleDeg");
        root.Remove("stallAileronWashout");
        root.Remove("stallElevatorWashout");
        root.Remove("cnAlphaSpin");

        return AircraftLoader.Parse(root.ToJsonString(), csv);
    }

    [Fact]
    public void AllRosterAircraft_DefineBoundedCompressibilityAndBuffetParameters()
    {
        IReadOnlyList<(string Id, AircraftDefinition Def)> roster = LoadRoster();
        Assert.Equal(61, roster.Count);

        var expectedBounds = new Dictionary<string, (double MinMcr, double MaxMcr)>
        {
            // Jets
            ["me262-a1a"] = (0.76, 0.82),
            ["ho229-v3"] = (0.79, 0.85),
            ["me163-b1a"] = (0.81, 0.87),
            ["ar234-b2"] = (0.73, 0.78),
            // Piston fighters
            ["spitfire-mk14"] = (0.70, 0.76),
            ["hurricane-mk2b"] = (0.65, 0.72),
            ["yak1"] = (0.68, 0.75),
            ["yak9"] = (0.68, 0.75),
            ["il2m3"] = (0.60, 0.68),
            ["spitfire-mk2a"] = (0.68, 0.74),
            ["spitfire-mk9"] = (0.68, 0.74),
            ["tempest-v"] = (0.72, 0.77),
            ["p51d-25"] = (0.72, 0.77),
            ["fw190-a8"] = (0.70, 0.75),
            ["fw190-d9"] = (0.70, 0.75),
            ["bf109-f2"] = (0.68, 0.74),
            ["bf109-g6"] = (0.68, 0.73),
            ["bf109-k4"] = (0.68, 0.73),
            ["p47b"] = (0.66, 0.72),
            ["p47d-25"] = (0.66, 0.72),
            ["la5fn"] = (0.68, 0.74),
            ["la7"] = (0.70, 0.76),
            ["typhoon-1b"] = (0.65, 0.70),
            ["p38j"] = (0.65, 0.70),
            ["p39q"] = (0.65, 0.71),
            ["yak3"] = (0.69, 0.75),
            ["i16"] = (0.62, 0.68),
            ["cr42"] = (0.58, 0.65),
            ["a6m2"] = (0.65, 0.72),
            ["a6m5"] = (0.67, 0.74),
            ["ki43"] = (0.65, 0.72),
            ["mc202"] = (0.68, 0.75),
            // Twin fighters / light attack
            ["mosquito-fb6"] = (0.68, 0.73),
            ["bf110-g4"] = (0.65, 0.70),
            ["a20g"] = (0.64, 0.69),
            // Medium & heavy bombers / dive bombers / transports
            ["ju87d"] = (0.61, 0.67),
            ["hs129"] = (0.61, 0.67),
            ["po2"] = (0.55, 0.62),
            ["fokker-dr1"] = (0.55, 0.62),
            ["albatros-dva"] = (0.55, 0.62),
            ["nieuport-17"] = (0.55, 0.62),
            ["sopwith-triplane"] = (0.55, 0.62),
            ["sopwith-camel"] = (0.55, 0.62),
            ["ju88-a4"] = (0.65, 0.70),
            ["pe2"] = (0.66, 0.72),
            ["il4"] = (0.62, 0.68),
            ["tu2"] = (0.66, 0.72),
            ["b26b"] = (0.64, 0.69),
            ["b25j"] = (0.63, 0.68),
            ["b17g"] = (0.62, 0.68),
            ["lancaster-b1"] = (0.62, 0.68),
            ["b24j"] = (0.62, 0.68),
            ["halifax-b3"] = (0.62, 0.68),
            ["wellington-bx"] = (0.60, 0.66),
            ["he111-h16"] = (0.62, 0.68),
            ["he177"] = (0.63, 0.70),
            ["c47"] = (0.61, 0.66),
            ["d3a1"] = (0.62, 0.67),
            ["g4m1"] = (0.62, 0.68),
            ["ju52-3m"] = (0.60, 0.65),
            ["sm79"] = (0.62, 0.68),
        };

        Assert.Equal(expectedBounds.Count, roster.Count);

        foreach ((string id, AircraftDefinition d) in roster)
        {
            Assert.True(expectedBounds.TryGetValue(id, out (double MinMcr, double MaxMcr) bounds),
                $"Unexpected aircraft id '{id}' missing from historical bounds table.");
            Assert.InRange(d.CriticalMach, bounds.MinMcr, bounds.MaxMcr);
            Assert.InRange(d.WaveDragFactor, 10.0, 30.0);
            Assert.InRange(d.MachTuckFactor, 0.10, 0.70);
            Assert.InRange(d.BuffetStrength, 0.02, 0.12);
            // Spec 0023 Phase 4 calibrates WingDropStrength to 0.6-1.2x ClAileronPerRad
            // (0.018..0.036 for ClAileron=0.030 transports/jets up to ~0.09 for high-aileron fighters).
            Assert.InRange(d.WingDropStrength, 0.015, 0.30);

            // Verify the raw JSON explicitly sets the four keys (not silently defaulting to 0).
            string json = File.ReadAllText(Path.Combine(AircraftRoot, id, "aircraft.json"));
            using JsonDocument doc = JsonDocument.Parse(json);
            JsonElement root = doc.RootElement;
            Assert.True(root.TryGetProperty("criticalMach", out _), $"{id}: missing criticalMach in JSON");
            Assert.True(root.TryGetProperty("machTuckFactor", out _), $"{id}: missing machTuckFactor in JSON");
            Assert.True(root.TryGetProperty("buffetStrength", out _), $"{id}: missing buffetStrength in JSON");
            Assert.True(root.TryGetProperty("wingDropStrength", out _), $"{id}: missing wingDropStrength in JSON");
        }
    }

    [Fact]
    public void Loader_DefaultsWaveDragFactorToLockConstant20WhenOmitted()
    {
        AircraftDefinition p47 = LoadOne("p47d-25");
        Assert.Equal(20.0, p47.WaveDragFactor, 12);

        string dir = Path.Combine(AircraftRoot, "p47d-25");
        JsonObject root = JsonNode.Parse(File.ReadAllText(Path.Combine(dir, "aircraft.json")))!.AsObject();
        root["waveDragFactor"] = 0.0;
        string csv = File.ReadAllText(Path.Combine(dir, root["aeroTable"]!.GetValue<string>()));
        AircraftDefinition zeroOverride = AircraftLoader.Parse(root.ToJsonString(), csv);
        Assert.Equal(0.0, zeroOverride.WaveDragFactor, 12);
    }

    [Fact]
    public void AllRosterAircraft_HighMachDiveAndPostStallStep_DoesNotAllocate()
    {
        foreach ((string id, AircraftDefinition d) in LoadRoster())
        {
            AtmosphereSample atm = Isa.Sample(6_000.0);
            double diveSpeed = (d.CriticalMach + 0.08) * atm.SpeedOfSoundMs;
            AircraftState diveState = AircraftState.CreateAirborne(d, 6_000.0, diveSpeed);
            var diveSim = new AircraftSimulator(d, diveState);
            diveSim.SetGearAndFlaps(0.0, 0.0);
            var diveControls = new Controls(Elevator: 0.02, Throttle: 0.8, GearDown: 0.0);

            for (int i = 0; i < 500; i++)
            {
                diveSim.Step(diveControls, Dt);
            }

            long diveAlloc = AllocationProbe.MinAllocatedBytes(
                beforeAttempt: () =>
                {
                    diveSim = new AircraftSimulator(d, diveState);
                    diveSim.SetGearAndFlaps(0.0, 0.0);
                },
                body: () =>
                {
                    for (int i = 0; i < 1_000; i++)
                    {
                        diveSim.Step(diveControls, Dt);
                    }
                });
            Assert.True(diveAlloc == 0, $"{id}: high-Mach step allocated {diveAlloc} bytes");

            // Post-stall buffet + wing drop path
            double alpha = d.AlphaStallRad + d.StallBlendRad * 1.5;
            double speed = 80.0;
            var stallState = new AircraftState
            {
                Position = new Vec3(0.0, 0.0, 3_000.0),
                VelocityEnu = new Vec3(
                    speed * DeterministicMath.Cos(alpha) * DeterministicMath.Cos(0.05),
                    speed * DeterministicMath.Sin(0.05),
                    speed * DeterministicMath.Sin(alpha) * DeterministicMath.Cos(0.05)),
                Orientation = Quat.Identity,
                AngularVelocityBody = Vec3.Zero,
                MassKg = d.MassKg,
                FuelKg = d.FuelMassKg,
            };
            var stallSim = new AircraftSimulator(d, stallState);
            stallSim.SetGearAndFlaps(0.0, 0.0);
            var stallControls = new Controls(Throttle: 0.5, GearDown: 0.0);

            for (int i = 0; i < 500; i++)
            {
                stallSim.Step(stallControls, Dt);
            }

            long stallAlloc = AllocationProbe.MinAllocatedBytes(
                beforeAttempt: () =>
                {
                    stallSim = new AircraftSimulator(d, stallState);
                    stallSim.SetGearAndFlaps(0.0, 0.0);
                },
                body: () =>
                {
                    for (int i = 0; i < 1_000; i++)
                    {
                        stallSim.Step(stallControls, Dt);
                    }
                });
            Assert.True(stallAlloc == 0, $"{id}: post-stall buffet step allocated {stallAlloc} bytes");
        }
    }

    [Fact]
    public void P38J_ExhibitsNoticeableNoseDownMachTuckAboveCriticalMach()
    {
        AircraftDefinition p38 = LoadOne("p38j");
        AircraftDefinition p51 = LoadOne("p51d-25");

        double cmSub = AeroModel.PitchMomentCoefficient(p38, 0.02, 0.0, 0.0, 0.50);
        double cmCrit = AeroModel.PitchMomentCoefficient(p38, 0.02, 0.0, 0.0, p38.CriticalMach);
        double cmDive = AeroModel.PitchMomentCoefficient(p38, 0.02, 0.0, 0.0, 0.78);

        Assert.Equal(cmSub, cmCrit, 15);
        double tuckDelta = cmDive - cmCrit;
        Assert.True(tuckDelta < -0.05, $"P-38J expected strong nose-down tuck at M=0.78, got {tuckDelta:F4}");

        // P-38J tuck slope exceeds laminar-wing P-51D at the same supercritical excursion.
        double p38AtDelta = AeroModel.PitchMomentCoefficient(p38, 0.02, 0.0, 0.0, p38.CriticalMach + 0.08)
            - AeroModel.PitchMomentCoefficient(p38, 0.02, 0.0, 0.0, p38.CriticalMach);
        double p51AtDelta = AeroModel.PitchMomentCoefficient(p51, 0.02, 0.0, 0.0, p51.CriticalMach + 0.08)
            - AeroModel.PitchMomentCoefficient(p51, 0.02, 0.0, 0.0, p51.CriticalMach);
        Assert.True(p38AtDelta < p51AtDelta,
            $"P-38J tuck ({p38AtDelta:F4}) should be stronger nose-down than P-51D ({p51AtDelta:F4})");

        // Verify full simulator dive behavior: above CriticalMach, neutral elevator produces
        // stronger nose-down pitch rate (negative omega.Y) than subcritical speed.
        AtmosphereSample atm = Isa.Sample(7_500.0);
        double subSpeed = 0.55 * atm.SpeedOfSoundMs;
        double superSpeed = 0.78 * atm.SpeedOfSoundMs;

        var simSub = new AircraftSimulator(p38, AircraftState.CreateAirborne(p38, 7_500.0, subSpeed));
        simSub.SetGearAndFlaps(0.0, 0.0);
        var simSuper = new AircraftSimulator(p38, AircraftState.CreateAirborne(p38, 7_500.0, superSpeed));
        simSuper.SetGearAndFlaps(0.0, 0.0);

        for (int i = 0; i < 60; i++)
        {
            simSub.Step(new Controls(Throttle: 0.8, GearDown: 0.0), Dt);
            simSuper.Step(new Controls(Throttle: 0.8, GearDown: 0.0), Dt);
        }

        Assert.True(simSuper.State.AngularVelocityBody.Y < simSub.State.AngularVelocityBody.Y,
            $"P-38J supercritical dive must pitch nose-down faster: super={simSuper.State.AngularVelocityBody.Y:F4}, sub={simSub.State.AngularVelocityBody.Y:F4}");
    }

    [Fact]
    public void SpitfireMk14_ToleratesHigherMachThanTyphoon1B()
    {
        AircraftDefinition spit14 = LoadOne("spitfire-mk14");
        AircraftDefinition typhoon = LoadOne("typhoon-1b");
        AircraftDefinition tempest = LoadOne("tempest-v");

        // Thin elliptical wing (Spitfire) and thin Hawker wing (Tempest) tolerate higher Mach
        // than the thick NACA 2219-root Typhoon.
        Assert.True(spit14.CriticalMach > typhoon.CriticalMach);
        Assert.True(tempest.CriticalMach > typhoon.CriticalMach);
        Assert.True(spit14.MachTuckFactor < typhoon.MachTuckFactor);
        Assert.True(tempest.MachTuckFactor < typhoon.MachTuckFactor);

        // At M=0.76, Typhoon has substantial wave drag and Mach tuck while Spitfire Mk XIV has far less.
        const double m = 0.76;
        double spitWaveCd = AeroModel.DragCoefficient(spit14, 0.02, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, m)
            - AeroModel.DragCoefficient(spit14, 0.02, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.4);
        double typhWaveCd = AeroModel.DragCoefficient(typhoon, 0.02, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, m)
            - AeroModel.DragCoefficient(typhoon, 0.02, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.4);
        Assert.True(spitWaveCd < typhWaveCd,
            $"Spitfire Mk XIV wave drag ({spitWaveCd:F5}) must be lower than Typhoon ({typhWaveCd:F5}) at M={m}");

        double spitTuck = AeroModel.PitchMomentCoefficient(spit14, 0.02, 0.0, 0.0, m)
            - AeroModel.PitchMomentCoefficient(spit14, 0.02, 0.0, 0.0, 0.4);
        double typhTuck = AeroModel.PitchMomentCoefficient(typhoon, 0.02, 0.0, 0.0, m)
            - AeroModel.PitchMomentCoefficient(typhoon, 0.02, 0.0, 0.0, 0.4);
        Assert.True(spitTuck > typhTuck, // both <= 0, Spitfire less negative
            $"Spitfire Mk XIV tuck ({spitTuck:F4}) must be milder than Typhoon ({typhTuck:F4}) at M={m}");
    }

    [Fact]
    public void Jets_ExceedPropFightersInCriticalMach()
    {
        AircraftDefinition me262 = LoadOne("me262-a1a");
        AircraftDefinition ar234 = LoadOne("ar234-b2");

        string[] propFighters =
        {
            "bf109-f2", "bf109-g6", "bf109-k4", "bf110-g4", "fw190-a8", "fw190-d9",
            "mosquito-fb6", "p38j", "p39q", "p47b", "p47d-25", "p51d-25",
            "hurricane-mk2b", "la7", "yak1", "yak9", "yak3", "i16", "spitfire-mk2a", "spitfire-mk9", "spitfire-mk14", "tempest-v", "typhoon-1b",
        };

        foreach (string fighterId in propFighters)
        {
            AircraftDefinition prop = LoadOne(fighterId);
            Assert.True(me262.CriticalMach > prop.CriticalMach,
                $"Me 262 M_cr ({me262.CriticalMach}) must exceed {fighterId} ({prop.CriticalMach})");
        }

        Assert.True(me262.CriticalMach > ar234.CriticalMach);
        Assert.True(ar234.CriticalMach > LoadOne("p47d-25").CriticalMach);
        Assert.True(ar234.CriticalMach > LoadOne("typhoon-1b").CriticalMach);

        // At Me 262's 6,000 m cruise/max speed (~870 km/h => M ≈ 0.764), no wave drag engages.
        double mCruise = (870.0 / 3.6) / Isa.Sample(6_000.0).SpeedOfSoundMs;
        double cdSub = AeroModel.DragCoefficient(me262, 0.01, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, 0.40);
        double cdMax = AeroModel.DragCoefficient(me262, 0.01, 0.0, 0.0, 0.0, 0.0, double.PositiveInfinity, mCruise);
        Assert.Equal(BitConverter.DoubleToInt64Bits(cdSub), BitConverter.DoubleToInt64Bits(cdMax));
    }

    [Fact]
    public void LowSpeedTakeoffRegime_IsBitIdenticalAcrossAllRosterAircraft()
    {
        double[] lowMachs = { 0.0, 0.10, 0.20, 0.30 };
        double[] alphas = { -0.05, 0.0, 0.08, 0.15 };

        foreach ((string id, AircraftDefinition d) in LoadRoster())
        {
            AircraftDefinition baseline = LoadWithoutCompressibilityAndBuffet(id);

            foreach (double alpha in alphas)
            {
                double clBase = AeroModel.LiftCoefficient(baseline, alpha, 0.05, d.Takeoff.Flaps, 0.15, 0.0);
                double cdBase = AeroModel.DragCoefficient(baseline, alpha, 0.05, d.Takeoff.Flaps, 1.0, 0.5, 0.15, 0.0);
                double cmBase = AeroModel.PitchMomentCoefficient(baseline, alpha, 0.05, 0.0, 0.0);

                foreach (double m in lowMachs)
                {
                    double cl = AeroModel.LiftCoefficient(d, alpha, 0.05, d.Takeoff.Flaps, 0.15, m);
                    double cd = AeroModel.DragCoefficient(d, alpha, 0.05, d.Takeoff.Flaps, 1.0, 0.5, 0.15, m);
                    double cm = AeroModel.PitchMomentCoefficient(d, alpha, 0.05, 0.0, m);

                    Assert.Equal(BitConverter.DoubleToInt64Bits(clBase), BitConverter.DoubleToInt64Bits(cl));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(cdBase), BitConverter.DoubleToInt64Bits(cd));
                    Assert.Equal(BitConverter.DoubleToInt64Bits(cmBase), BitConverter.DoubleToInt64Bits(cm));
                }
            }

            // Full 6-DOF low-speed cruise/climb trajectory (M <= 0.30, unstalled, well below Vne) is bit-identical
            // to the baseline with compressibility and buffet removed.
            double lowSpeedMs = d.VneIasMs > 125.0 ? 95.0 : d.VneIasMs * 0.65;
            var simNew = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 500.0, lowSpeedMs));
            simNew.SetGearAndFlaps(0.0, 0.0);
            var simOld = new AircraftSimulator(baseline, AircraftState.CreateAirborne(baseline, 500.0, lowSpeedMs));
            simOld.SetGearAndFlaps(0.0, 0.0);
            var controls = new Controls(Elevator: 0.0, Throttle: 0.75, GearDown: 0.0);

            for (int tick = 0; tick < 2 * 240; tick++)
            {
                simNew.Step(controls, Dt);
                simOld.Step(controls, Dt);
                Assert.True(simNew.Telemetry.Mach <= 0.30,
                    $"{id}: expected M <= 0.30 in low-speed flight, got {simNew.Telemetry.Mach:F3}");
                Assert.Equal(0.0, simNew.Telemetry.BuffetIntensity, 15);
            }

            Assert.Equal(simOld.State.StateHash(), simNew.State.StateHash());
        }
    }
}
