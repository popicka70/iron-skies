using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Engine-free replica of <c>Main --formation-test</c> (flat physics): an 18-ship B-26 combat
/// box flies the gate route, the leader is destroyed at 120 s, and station errors are sampled
/// once a second exactly as <c>Main.SampleFormationErrors</c> does.
/// </summary>
public static class FormationGateScenario
{
    public readonly record struct Result(
        double LevelMean, double LevelP95, double TurnP95, double MinSeparation,
        double SuccessionSeconds, double ReformedSeconds, double ReformedMean, bool Safe, double MaxAlphaDeg)
    {
        public bool Pass => LevelMean <= 15.0 && LevelP95 <= 35.0 && TurnP95 <= 60.0
            && SuccessionSeconds >= 0.0 && SuccessionSeconds <= 1.0
            && ReformedSeconds >= 0.0 && ReformedSeconds <= 60.0 && ReformedMean <= 25.0 && Safe;

        public override string ToString() =>
            $"levelMean={LevelMean:F2} levelP95={LevelP95:F2} turnP95={TurnP95:F2} minSep={MinSeparation:F1} " +
            $"succession={SuccessionSeconds:F3} reformedAt={ReformedSeconds:F1} reformedMean={ReformedMean:F1} safe={Safe} maxAlpha={MaxAlphaDeg:F1} pass={Pass}";
    }

    public static Result Run(string typeId = "b26b", string formationId = "combat-box", int size = 18, double seconds = 210.0, double? leaderBankLimitDeg = null)
    {
        const double dt = 1.0 / 240.0;
        string root = AppContext.BaseDirectory;
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(root, "aircraft", typeId));
        FormationCatalog catalog = FormationCatalog.Parse(File.ReadAllText(Path.Combine(root, "ai", "formations.json")));
        FormationGeometry geometry = catalog.CreateGeometry(formationId, size, d.WingSpanM, 0xA11CE51UL);
        FormationTypeProfile profile = catalog.TypeProfileFor(typeId);
        int n = geometry.Slots.Length;
        const double altitude = 1500.0, speed = 85.0, heading = System.Math.PI;
        AircraftState leader = AircraftState.CreateAirborne(d, altitude, speed, heading, 0.0, 4200.0);
        Vec3 forward = leader.Orientation.Rotate(Vec3.UnitX);
        Vec3 right = leader.Orientation.Rotate(Vec3.UnitY);
        Vec3 down = leader.Orientation.Rotate(Vec3.UnitZ);
        var route = new[]
        {
            new FormationRouteWaypoint(leader.Position + forward * 9000.0, 85.0, 4.0),
            new FormationRouteWaypoint(leader.Position + forward * 10_500.0 + right * 402.0, 85.0, 4.0),
            new FormationRouteWaypoint(leader.Position + forward * 12_098.0 + right * 1500.0, 85.0, 4.0),
            new FormationRouteWaypoint(leader.Position + forward * 12_000.0 + right * 3000.0, 85.0, 4.0),
            new FormationRouteWaypoint(leader.Position + forward * 12_000.0 + right * 9000.0, 85.0, 4.0),
        };
        var sims = new AircraftSimulator[n];
        for (int i = 0; i < n; i++)
        {
            FormationSlot slot = geometry.Slots[i];
            Vec3 p = leader.Position + right * slot.RightMeters - forward * slot.BackMeters + down * slot.DownMeters;
            sims[i] = new AircraftSimulator(d, AircraftState.CreateAirborne(d, p.Z, speed, heading, p.X, p.Y),
                FlatGround.Instance, 0xF02A7A110001UL + (ulong)i * 0x9E3779B9UL);
        }

        var formation = new Formation(geometry, route, waypointPassRadiusMeters: 3000.0, turnLookAheadScale: 0.20,
            leaderBankLimitRad: (leaderBankLimitDeg ?? profile.LeaderBankLimitDeg) * DeterministicMath.DegToRad,
            slotAileronGain: profile.SlotAileronGain, stationRecoveryGain: profile.StationRecoveryGain,
            recoveryClearanceMeters: profile.RecoveryClearanceMeters);
        var states = new AircraftState[n];
        var destroyed = new bool[n];
        var controls = new Controls[n];
        var level = new List<double>();
        var turn = new List<double>();
        int initialLeader = formation.LeaderIndex;
        double succession = -1.0, reformed = -1.0, reformedMean = -1.0, minSep = double.MaxValue, maxAlpha = 0.0;
        int stable = 0;
        bool safe = true;
        int ticks = (int)(seconds * 240.0);
        for (int tick = 1; tick <= ticks; tick++)
        {
            if (tick == 120 * 240)
            {
                sims[formation.LeaderIndex].Health = 0.0;
            }
            for (int i = 0; i < n; i++)
            {
                states[i] = sims[i].State;
                destroyed[i] = sims[i].Destroyed;
            }
            formation.Compute(states, destroyed, controls, dt);
            for (int i = 0; i < n; i++)
            {
                sims[i].Step(sims[i].Destroyed ? new Controls(GearDown: 0.0, Mixture: 0.9) : controls[i], dt);
            }

            int lead = formation.LeaderIndex;
            if (succession < 0.0 && tick > 120 * 240 && lead != initialLeader && lead >= 0)
            {
                succession = (tick - 120 * 240) * dt;
            }
            if (tick % 60 == 0)
            {
                for (int i = 0; i < n; i++)
                    for (int j = i + 1; j < n; j++)
                        if (!sims[i].Destroyed && !sims[j].Destroyed)
                            minSep = System.Math.Min(minSep, (sims[i].State.Position - sims[j].State.Position).Length);
            }
            if (tick % 240 == 0)
            {
                double t = tick * dt, bank = System.Math.Abs(formation.LeaderDesiredBankRad), sum = 0.0;
                int count = 0;
                for (int i = 0; i < n; i++)
                {
                    if (sims[i].Destroyed) continue;
                    double alpha = System.Math.Abs(sims[i].Telemetry.AlphaRad) * 180.0 / System.Math.PI;
                    maxAlpha = System.Math.Max(maxAlpha, alpha);
                    if (sims[i].State.Position.Z < 300.0 || sims[i].Telemetry.AlphaRad >= d.AlphaStallRad || sims[i].Crashed) safe = false;
                    if (i == formation.LeaderIndex) continue;
                    double e = formation.StationErrorFor(i);
                    sum += e; count++;
                    if (t >= 60.0 && t < 120.0) (bank < 2.0 * DeterministicMath.DegToRad ? level : turn).Add(e);
                }
                double mean = count > 0 ? sum / count : double.MaxValue;
                if (succession >= 0.0 && reformed < 0.0 && formation.SuccessionSecondsRemaining <= 0.0 && (tick - 120 * 240) * dt <= 60.0)
                {
                    stable = mean <= 25.0 ? stable + 1 : 0;
                    if (stable >= 2) { reformed = (tick - 120 * 240) * dt; reformedMean = mean; }
                }
                if (tick == 180 * 240 && reformed < 0.0) reformedMean = mean;
            }
        }

        static double P95(List<double> v)
        {
            if (v.Count == 0) return 0.0;
            var s = v.OrderBy(x => x).ToArray();
            return s[System.Math.Min(s.Length - 1, (int)System.Math.Ceiling(0.95 * s.Length) - 1)];
        }
        return new Result(level.Count > 0 ? level.Average() : 0.0, P95(level), P95(turn), minSep, succession, reformed, reformedMean, safe, maxAlpha);
    }
}
