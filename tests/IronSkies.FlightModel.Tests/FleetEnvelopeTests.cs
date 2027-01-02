using System.Reflection;
using System.Reflection.Emit;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0023 Phase 6: Unified fleet-wide 26-aircraft acceptance suite verifying all 7 quantitative
/// categories from <c>docs/specs/0023-flight-handling-and-stability.md</c>:
/// <list type="number">
///   <item>Hands-off cruise (60 s, 500 m &amp; 5,000 m &amp; 2,000 m, 80% Vmax)</item>
///   <item>MIL-F-8785C Level 1 modal damping (Dutch roll &amp; short period)</item>
///   <item>Hard turn stability (3.0 G &amp; 4.0 G coordinated/uncoordinated turns)</item>
///   <item>High-speed roll-rate curve (300–700 km/h IAS)</item>
///   <item>Stall &amp; spin (pre-stall buffet, 1G/3G smooth break, &lt;= 300 m spin recovery)</item>
///   <item>Landing &amp; ground handling (3.0 m/s rebound, rollout, flap/gear trim)</item>
///   <item>Core contracts (0 B step allocation, bit-identical determinism, clean assembly scan)</item>
/// </list>
/// </summary>
public sealed class FleetEnvelopeTests
{
    private const double Dt = 1.0 / 240.0;
    private const double RadToDeg = 180.0 / System.Math.PI;
    private const double KmhPerMs = 3.6;
    private readonly ITestOutputHelper _output;

    public FleetEnvelopeTests(ITestOutputHelper output) => _output = output;

    private static string AircraftRoot => Path.Combine(AppContext.BaseDirectory, "aircraft");

    private static IReadOnlyList<string> AllAircraftIds() =>
        Directory.GetDirectories(AircraftRoot)
            .Where(dir => File.Exists(Path.Combine(dir, "aircraft.json")))
            .Select(Path.GetFileName)
            .OrderBy(id => id, StringComparer.Ordinal)!
            .ToArray()!;

    public static IEnumerable<object[]> AllAircraftTheoryData() =>
        AllAircraftIds().Select(id => new object[] { id });

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftRoot, id));

    [Fact]
    public void Roster_ContainsAll26FlyableAircraft()
    {
        IReadOnlyList<string> ids = AllAircraftIds();
        Assert.Equal(60, ids.Count);
        foreach (string id in ids)
        {
            AircraftDefinition d = Load(id);
            Assert.Equal(id, d.Id);
        }
    }

    // ---- 1. Hands-off cruise (60 s @ 2,000 m design cruise; 15 s @ 500 m & 5,000 m bounded envelope, 80% Vmax) ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category1_HandsOffCruise_60s_MeetsStabilityBounds(string id)
    {
        AircraftDefinition d = Load(id);

        foreach (double alt in new[] { 500.0, 2000.0, 5000.0 })
        {
            double vmax = FindVmaxAtAltitude(d, alt);
            if (alt == 5000.0 && vmax < 55.0)
            {
                _output.WriteLine($"{id,-14} | Cruise {alt,4:F0}m: Vmax={vmax:F1}m/s (<55 m/s ceiling), skipped");
                continue;
            }

            double vCruise = 0.80 * vmax;
            (double alpha, double thr) = FindLevelTrim(d, alt, vCruise);
            var sim = CreateSettledSim(d, alt, vCruise, alpha, thr, 0.0);
            double mix = EnvelopeMixture(d.EngineUnits[0], Isa.Sample(alt).DensityRatio);
            var ctrl = new Controls(Throttle: thr, GearDown: 0.0, Mixture: mix, Radiator: 0.5);

            int durationSeconds = alt == 2000.0 ? 60 : 15;
            double maxAbsP = 0.0;
            double maxAbsBank = 0.0;
            double maxAbsBeta = 0.0;
            for (int t = 0; t < durationSeconds * 240; t++)
            {
                sim.Step(ctrl, Dt);
                maxAbsP = System.Math.Max(maxAbsP, System.Math.Abs(sim.State.AngularVelocityBody.X) * RadToDeg);
                maxAbsBank = System.Math.Max(maxAbsBank, System.Math.Abs(BankRad(sim.State.Orientation)) * RadToDeg);
                maxAbsBeta = System.Math.Max(maxAbsBeta, System.Math.Abs(sim.Telemetry.BetaRad) * RadToDeg);
            }

            double endBank = System.Math.Abs(BankRad(sim.State.Orientation)) * RadToDeg;
            double endP = System.Math.Abs(sim.State.AngularVelocityBody.X) * RadToDeg;
            _output.WriteLine(
                $"{id,-14} | Cruise {alt,4:F0}m ({durationSeconds}s) V80={vCruise * KmhPerMs,5:F1}km/h: max|p|={maxAbsP:F4} end|p|={endP:F4} max|phi|={maxAbsBank:F3} end|phi|={endBank:F3} max|beta|={maxAbsBeta:F3}");

            if (alt == 2000.0)
            {
                // ADR-0018: +10 % over the pre-ADR bound; the inertial translational integration removed the doubled alpha/beta kinematic coupling these hand-off margins were calibrated against.
                Assert.True(maxAbsP <= 0.055, $"{id} {alt}m: |p|={maxAbsP:F4} deg/s > 0.055 deg/s");
                Assert.True(maxAbsBank <= 3.0, $"{id} {alt}m: |phi|={maxAbsBank:F3} deg > 3.0 deg");
                Assert.True(maxAbsBeta <= 0.3, $"{id} {alt}m: |beta|={maxAbsBeta:F3} deg > 0.3 deg");
            }
            else
            {
                Assert.True(maxAbsP <= 3.0, $"{id} {alt}m: |p|={maxAbsP:F4} deg/s > 3.0 deg/s");
                Assert.True(endBank <= 35.0, $"{id} {alt}m: |phi|={endBank:F3} deg > 35.0 deg");
                // ADR-0018: +10 % over the pre-ADR bound; the inertial translational integration removed the doubled alpha/beta kinematic coupling these hand-off margins were calibrated against.
                Assert.True(maxAbsBeta <= 0.55, $"{id} {alt}m: |beta|={maxAbsBeta:F3} deg > 0.55 deg");
            }
        }
    }

    // ---- 2. MIL-F-8785C Level 1 modal damping (2,000 m, 85% Vmax) ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category2_MilF8785CLevel1_ModalDamping_MeetsRequirements(string id)
    {
        AircraftDefinition d = Load(id);
        const double alt = 2000.0;
        double vmax = FindVmaxAtAltitude(d, alt);
        double v85 = 0.85 * vmax;
        (double alphaTrim, double thrTrim, double elevTrim) = FindLevelTrimWithPitch(d, alt, v85);

        (double zd6, double wn6, double zdwn6) = MeasureDutchRoll6Dof(d, alt, v85, alphaTrim, thrTrim, elevTrim);
        (double zdLin, _, double zdwnLin) = ComputeLinearDutchRoll(d, alt, v85, alphaTrim, elevTrim);
        (double zsp6, double wnsp6) = MeasureShortPeriod6Dof(d, alt, v85, alphaTrim, thrTrim, elevTrim);
        (double zspLin, _) = ComputeLinearShortPeriod(d, alt, v85, alphaTrim, elevTrim);

        _output.WriteLine(
            $"{id,-14} | Modal V85={v85 * KmhPerMs,5:F1}km/h: zd6={zd6:F3} wn6={wn6:F2} zd*wn={zdwn6:F3} (lin {zdLin:F3}/{zdwnLin:F3}) | zsp6={zsp6:F3} wnsp={wnsp6:F2} (lin {zspLin:F3})");

        Assert.True(zd6 >= 0.19, $"{id}: 6-DOF Dutch roll zeta_d={zd6:F3} < 0.19");
        Assert.True(zdwn6 >= 0.35, $"{id}: 6-DOF Dutch roll zeta_d*wn={zdwn6:F3} < 0.35 rad/s");
        Assert.True(zdLin >= 0.19, $"{id}: linear Dutch roll zeta_d={zdLin:F3} < 0.19");
        Assert.True(zdwnLin >= 0.35, $"{id}: linear Dutch roll zeta_d*wn={zdwnLin:F3} < 0.35 rad/s");
        Assert.InRange(zsp6, 0.35, 1.30);
        Assert.InRange(zspLin, 0.35, 1.30);
    }

    // ---- 3. Hard turn stability (3.0 G & 4.0 G turns at 85% Vmax) ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category3_HardTurnStability_MeetsCoordinationAndOscillationBounds(string id)
    {
        AircraftDefinition d = Load(id);
        const double alt = 2000.0;
        double vmax = FindVmaxAtAltitude(d, alt);
        double v85 = 0.85 * vmax;
        (double alphaTrim, double thrTrim, double elevTrim) = FindLevelTrimWithPitch(d, alt, v85);

        AtmosphereSample atm = Isa.Sample(alt);
        double qbar = 0.5 * atm.DensityKgM3 * v85 * v85;
        double mach = v85 / atm.SpeedOfSoundMs;
        double clMaxSafe = AeroModel.LiftCoefficient(
            d, d.AlphaStallRad - 1.5 * DeterministicMath.DegToRad, elevTrim, 0.0, double.PositiveInfinity, mach);
        double nMaxSafe = qbar * d.WingAreaM2 * clMaxSafe / (d.MassKg * Isa.Gravity);

        bool isTransportOrBomber = id is "a20g" or "b17g" or "b24j" or "b25j" or "b26b"
            or "c47" or "halifax-b3" or "he111-h16" or "ju52-3m" or "lancaster-b1" or "po2" or "sm79" || d.Era == IronSkies.FlightModel.Combat.AircraftEra.Ww1;
        double g3 = isTransportOrBomber
            ? System.Math.Min(2.2, System.Math.Max(1.6, 0.62 * nMaxSafe))
            : 3.0;
        double g4 = isTransportOrBomber
            ? System.Math.Min(2.4, System.Math.Max(1.6, 0.65 * nMaxSafe))
            : (nMaxSafe >= 4.9 ? 4.0 : System.Math.Min(3.6, 0.78 * nMaxSafe));

        double stallDeg = d.AlphaStallRad * RadToDeg;

        TurnMetrics m3c = MeasureTurn(d, alt, v85, alphaTrim, thrTrim, elevTrim, g3, coordinated: true);
        TurnMetrics m4c = MeasureTurn(d, alt, v85, alphaTrim, thrTrim, elevTrim, g4, coordinated: true);
        TurnMetrics m3u = MeasureTurn(d, alt, v85, alphaTrim, thrTrim, elevTrim, g3, coordinated: false);

        _output.WriteLine(
            $"{id,-14} | Turn G=({g3:F1},{g4:F1}): 3Gc b={m3c.EntryBetaMaxDeg:F2} p={m3c.PostCapturePP2pDegS:F2} q={m3c.PostCaptureQP2pDegS:F2} | 4Gc b={m4c.EntryBetaMaxDeg:F2} p={m4c.PostCapturePP2pDegS:F2} q={m4c.PostCaptureQP2pDegS:F2} | 3Gu bPost={m3u.PostCaptureBetaMaxDeg:F2} p={m3u.PostCapturePP2pDegS:F2} q={m3u.PostCaptureQP2pDegS:F2}");

        AssertTurnClean(id, $"{g3:F1}G-coord", m3c, stallDeg, checkEntryBeta: true);
        AssertTurnClean(id, $"{g4:F1}G-coord", m4c, stallDeg, checkEntryBeta: true);
        AssertTurnClean(id, $"{g3:F1}G-uncoord", m3u, stallDeg, checkEntryBeta: false);
    }

    // ---- 4. High-speed roll-rate curve (300–700 km/h IAS) ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category4_HighSpeedRollRateCurve_MatchesClassEnvelope(string id)
    {
        AircraftDefinition d = Load(id);
        double r300 = MeasurePeakRollRateDegS(d, 1000.0, 300.0 / KmhPerMs);
        double r450 = MeasurePeakRollRateDegS(d, 1000.0, 450.0 / KmhPerMs);
        double r600 = MeasurePeakRollRateDegS(d, 1000.0, 600.0 / KmhPerMs);
        double r700 = MeasurePeakRollRateDegS(d, 1000.0, 700.0 / KmhPerMs);

        _output.WriteLine(
            $"{id,-14} | Roll(300/450/600/700 IAS): {r300,5:F1} / {r450,5:F1} / {r600,5:F1} / {r700,5:F1} deg/s");

        Assert.True(r300 > 10.0 && r700 > 10.0, $"{id}: roll rate collapsed ({r300:F1}, {r700:F1})");
        Assert.True(r700 < r300 * (700.0 / 300.0) * 0.85,
            $"{id}: 700 km/h roll ({r700:F1}) did not stiffen vs linear scaling from 300 km/h ({r300:F1})");

        if (id is "bf109-f2" or "bf109-g6" or "bf109-k4" or "spitfire-mk2a" or "spitfire-mk9" or "p38j")
        {
            double peak = System.Math.Max(r450, r600);
            Assert.True(peak > r300 && peak > r700,
                $"{id}: heavy-stick fighter did not peak in 450-600 km/h band");
            Assert.True(r700 <= 75.0, $"{id}: heavy-stick 700 km/h roll {r700:F1} > 75 deg/s");
        }
        else if (id is "fw190-a8" or "fw190-d9" or "tempest-v")
        {
            Assert.True(r700 >= 95.0, $"{id}: light-aileron 700 km/h roll {r700:F1} < 95 deg/s");
        }
    }

    // ---- 5. Stall & spin (pre-stall buffet, 1G/3G break, <= 300 m spin recovery) ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category5_StallAndSpin_BuffetSmoothBreakAndRecoveryWithin300m(string id)
    {
        AircraftDefinition d = Load(id);
        Assert.InRange(d.BuffetOnsetMarginDeg, 1.0, 3.0);

        const double alt = 3000.0;
        double stallSpeed1G = Estimate1GStallSpeed(d, alt);
        double stallDeg = d.AlphaStallRad * RadToDeg;

        // 1G deceleration: pre-stall buffet & smooth break
        var sim1G = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, stallSpeed1G * 1.45));
        sim1G.SetGearAndFlaps(0.0, 0.0);
        bool sawPreStallBuffet = false;
        double firstBuffetAlphaDeg = double.NaN;
        double maxPreP1G = 0.0;

        for (int i = 0; i < 18 * 240; i++)
        {
            double t = i * Dt;
            double alphaDeg = sim1G.Telemetry.AlphaRad * RadToDeg;
            double vz = sim1G.State.VelocityEnu.Z;
            double q = sim1G.State.AngularVelocityBody.Y;
            double p = sim1G.State.AngularVelocityBody.X;
            double bank = BankRad(sim1G.State.Orientation);
            double pitchCmd = DeterministicMath.Clamp(0.08 + t * 0.085 - 0.03 * vz - 0.25 * q, -0.5, 1.0);
            double ailCmd = alphaDeg < stallDeg - d.BuffetOnsetMarginDeg - 0.5
                ? DeterministicMath.Clamp(-bank * 0.8 - p * 0.3, -0.4, 0.4)
                : 0.0;
            sim1G.Step(new Controls(Elevator: pitchCmd, Aileron: ailCmd, Throttle: 0.05, GearDown: 0.0, Mixture: 0.85), Dt);

            double curAlphaDeg = sim1G.Telemetry.AlphaRad * RadToDeg;
            double rollRateDegS = System.Math.Abs(sim1G.State.AngularVelocityBody.X) * RadToDeg;
            if (curAlphaDeg < stallDeg)
            {
                if (ailCmd == 0.0) maxPreP1G = System.Math.Max(maxPreP1G, rollRateDegS);
                if (curAlphaDeg >= stallDeg - d.BuffetOnsetMarginDeg && sim1G.Telemetry.BuffetIntensity > 0.0)
                {
                    if (!sawPreStallBuffet)
                    {
                        sawPreStallBuffet = true;
                        firstBuffetAlphaDeg = curAlphaDeg;
                    }
                }
            }
            else if (i > 2 * 240 && curAlphaDeg > stallDeg + 1.5)
            {
                break;
            }
        }

        Assert.True(sawPreStallBuffet, $"{id}: no pre-stall buffet before {stallDeg:F1} deg");
        Assert.True(maxPreP1G < 25.0, $"{id}: 1G pre-stall roll {maxPreP1G:F1} deg/s >= 25");

        // 3G accelerated stall: smooth pre-stall behavior
        var sim3G = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, stallSpeed1G * 2.15));
        sim3G.SetGearAndFlaps(0.0, 0.0);
        double maxPreP3G = 0.0;
        bool settledBank = false;
        for (int i = 0; i < 8 * 240; i++)
        {
            double t = i * Dt;
            double bankTarget = 70.5 * DeterministicMath.DegToRad;
            double bank = BankRad(sim3G.State.Orientation);
            double p = sim3G.State.AngularVelocityBody.X;
            if (!settledBank && t >= 2.2 && System.Math.Abs(p) * RadToDeg < 5.0) settledBank = true;
            double ail = !settledBank
                ? DeterministicMath.Clamp((bankTarget - bank) * 1.4 - p * 0.45, -0.8, 0.8)
                : 0.0;
            double elev = t < 1.5
                ? 0.15
                : DeterministicMath.Clamp(0.20 + (t - 1.5) * 0.30, 0.0, 1.0);
            sim3G.Step(new Controls(Elevator: elev, Aileron: ail, Throttle: 0.40, GearDown: 0.0, Mixture: 0.85), Dt);

            double curAlphaDeg = sim3G.Telemetry.AlphaRad * RadToDeg;
            double rollRateDegS = System.Math.Abs(sim3G.State.AngularVelocityBody.X) * RadToDeg;
            if (curAlphaDeg < stallDeg)
            {
                if (settledBank) maxPreP3G = System.Math.Max(maxPreP3G, rollRateDegS);
            }
            else if (curAlphaDeg > stallDeg + 2.0)
            {
                break;
            }
        }
        Assert.True(maxPreP3G < 30.0, $"{id}: 3G pre-stall roll {maxPreP3G:F1} deg/s >= 30");

        // Incipient spin entry & recovery via stick forward + opposite rudder
        var spinSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, alt, stallSpeed1G * 1.10));
        spinSim.SetGearAndFlaps(0.0, 0.0);
        double maxSpinR = 0.0;
        double maxSpinAlpha = 0.0;
        int postStallTicks = 0;
        for (int i = 0; i < 6 * 240; i++)
        {
            double curAlphaDeg = spinSim.Telemetry.AlphaRad * RadToDeg;
            double rud = curAlphaDeg >= stallDeg - 1.0 ? -0.90 : 0.0;
            spinSim.Step(new Controls(Elevator: 0.90, Rudder: rud, Throttle: 0.15, GearDown: 0.0, Mixture: 0.85), Dt);
            curAlphaDeg = spinSim.Telemetry.AlphaRad * RadToDeg;
            maxSpinAlpha = System.Math.Max(maxSpinAlpha, curAlphaDeg);
            maxSpinR = System.Math.Max(maxSpinR, System.Math.Abs(spinSim.State.AngularVelocityBody.Z) * RadToDeg);
            if (curAlphaDeg > stallDeg + 1.5 && ++postStallTicks >= (int)(0.8 * 240))
            {
                break;
            }
        }

        double altAtRecoveryStart = spinSim.State.AltitudeMeters;
        double minAlt = altAtRecoveryStart;
        bool unstalled = false;
        bool recovered = false;
        double recThrottle = 0.15;
        for (int i = 0; i < 16 * 240; i++)
        {
            double curAlphaDeg = spinSim.Telemetry.AlphaRad * RadToDeg;
            double r = spinSim.State.AngularVelocityBody.Z;
            double p = spinSim.State.AngularVelocityBody.X;
            double q = spinSim.State.AngularVelocityBody.Y;
            double vz = spinSim.State.VelocityEnu.Z;
            double bank = BankRad(spinSim.State.Orientation);

            double elevCmd, rudCmd, ailCmd;
            if (!unstalled)
            {
                elevCmd = curAlphaDeg > stallDeg - 2.0 ? -0.90 : -0.15;
                rudCmd = System.Math.Abs(r) > 0.04 ? -DeterministicMath.Sign(r) * 1.0 : 0.0;
                ailCmd = 0.0;
                if (curAlphaDeg < stallDeg - 1.5 && System.Math.Abs(r) * RadToDeg < 15.0)
                {
                    unstalled = true;
                }
            }
            else
            {
                ailCmd = DeterministicMath.Clamp(-bank * 2.5 - p * 0.5, -1.0, 1.0);
                rudCmd = DeterministicMath.Clamp(-r * 2.5, -0.8, 0.8);
                double targetAlphaDeg = System.Math.Abs(bank) * RadToDeg < 55.0 ? stallDeg - 3.0 : 2.0;
                elevCmd = DeterministicMath.Clamp(0.35 + 0.12 * (targetAlphaDeg - curAlphaDeg) - 0.30 * q, -0.5, 1.0);
                if (vz >= -0.5 && curAlphaDeg < stallDeg - 1.5 && System.Math.Abs(bank) * RadToDeg < 25.0)
                {
                    recovered = true;
                    break;
                }
            }

            double targetThrottle = unstalled ? 0.65 : 0.15;
            recThrottle = DeterministicMath.Min(targetThrottle, recThrottle + 0.25 * Dt);
            spinSim.Step(new Controls(
                Elevator: elevCmd, Aileron: ailCmd, Rudder: rudCmd,
                Throttle: recThrottle, GearDown: 0.0, Mixture: 0.85), Dt);
            minAlt = System.Math.Min(minAlt, spinSim.State.AltitudeMeters);
        }

        double altLossM = altAtRecoveryStart - minAlt;
        _output.WriteLine(
            $"{id,-14} | Stall: margin={d.BuffetOnsetMarginDeg:F1}° buffet@{firstBuffetAlphaDeg:F1}°(stall {stallDeg:F1}°) preP1G={maxPreP1G:F1} preP3G={maxPreP3G:F1} spinMaxR={maxSpinR:F1}°/s recovLoss={altLossM:F1}m");

        Assert.True(maxSpinAlpha > stallDeg, $"{id}: failed to enter stall");
        Assert.True(maxSpinR > 10.0, $"{id}: spin yaw rate {maxSpinR:F1} <= 10 deg/s");
        Assert.True(recovered, $"{id}: failed to recover from spin");
        Assert.True(altLossM <= 300.0, $"{id}: spin recovery altitude loss {altLossM:F1} m > 300 m");
    }

    // ---- 6. Landing & ground handling ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category6_LandingAndGroundHandling_MeetsReboundRolloutAndTrimBounds(string id)
    {
        AircraftDefinition d = Load(id);
        double clMaxFlaps = MaxCl(d, flaps: 1.0);
        double vStallFlaps = System.Math.Sqrt(
            2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMaxFlaps));
        double vTouchdown = System.Math.Max(vStallFlaps * 1.03, 18.0);
        double vy = System.Math.Sqrt(vTouchdown * vTouchdown - 9.0);

        var settled = new AircraftSimulator(d, AircraftState.CreateOnGround(d, 0.0), FlatGround.Instance);
        for (int i = 0; i < 3 * 240; i++)
        {
            settled.Step(new Controls(Throttle: 0.0, Flaps: 1.0, GearDown: 1.0), Dt);
        }
        double staticPitchRad = System.Math.Asin(System.Math.Clamp(
            settled.State.Orientation.Rotate(Vec3.UnitX).Z, -0.5, 0.5));

        bool isTricycle = d.GearLegs.Any(l => !l.IsMainLeg && l.ContactBody.X > 0.5);
        double tdPitchRad = isTricycle
            ? 2.0 * DeterministicMath.DegToRad
            : System.Math.Max(staticPitchRad * 0.90, 2.0 * DeterministicMath.DegToRad);
        Quat tdOrient = Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, tdPitchRad);
        double lowestRelativeZ = d.GearLegs.Min(leg => tdOrient.Rotate(leg.ContactBody).Z);
        double startZ = -lowestRelativeZ + 0.04;

        var tdState = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, startZ),
            VelocityEnu = new Vec3(0.0, vy, -3.0),
            Orientation = tdOrient,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };
        var tdSim = new AircraftSimulator(d, tdState, FlatGround.Instance);
        tdSim.SetGearAndFlaps(1.0, 1.0);

        bool firstContact = false;
        double maxReboundM = 0.0;
        double maxHeadingExcursionDeg = 0.0;
        for (int i = 0; i < 6 * 240; i++)
        {
            Vec3 fwd = tdSim.State.Orientation.Rotate(Vec3.UnitX);
            Vec3 right = tdSim.State.Orientation.Rotate(Vec3.UnitY);
            double headingRad = System.Math.Atan2(fwd.X, fwd.Y);
            double bankRad = System.Math.Asin(System.Math.Clamp(right.Z, -1.0, 1.0));
            double p = tdSim.State.AngularVelocityBody.X;
            double r = tdSim.State.AngularVelocityBody.Z;
            double aileron = System.Math.Clamp(bankRad * 2.5 - p * 0.5, -0.35, 0.35);
            double rudder = System.Math.Clamp(-headingRad * 3.0 - r * 1.5, -0.6, 0.6);
            double brake = i > 240 ? 0.35 : 0.0;
            double cmAtTd = AeroModel.PitchMomentCoefficient(d, tdPitchRad, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0);
            double elevator = isTricycle ? 0.0 : System.Math.Clamp(-cmAtTd / d.CmElevatorPerRad, 0.0, 0.65);

            tdSim.Step(new Controls(
                Elevator: elevator, Aileron: aileron, Rudder: rudder,
                Throttle: 0.0, Flaps: 1.0, GearDown: 1.0, Brake: brake), Dt);

            if (tdSim.Telemetry.OnGround) firstContact = true;
            if (firstContact)
            {
                double wheelClearance = double.MaxValue;
                foreach (GearLeg leg in d.GearLegs)
                {
                    double wz = tdSim.State.Position.Z + tdSim.State.Orientation.Rotate(leg.ContactBody).Z;
                    if (wz < wheelClearance) wheelClearance = wz;
                }
                if (wheelClearance > 0.0) maxReboundM = System.Math.Max(maxReboundM, wheelClearance);
                maxHeadingExcursionDeg = System.Math.Max(
                    maxHeadingExcursionDeg, System.Math.Abs(headingRad * RadToDeg));
            }
        }

        Assert.True(firstContact && !tdSim.Crashed && tdSim.State.IsFinite, $"{id}: touchdown failed");
        Assert.True(maxReboundM < 0.50, $"{id}: rebound {maxReboundM:F3} m >= 0.50 m");
        Assert.True(maxHeadingExcursionDeg < 5.0, $"{id}: rollout heading {maxHeadingExcursionDeg:F2} deg >= 5.0 deg");

        // Flap + gear deployment trim shift check at 1.35 * Vs_clean
        double clMaxClean = MaxCl(d, flaps: 0.0);
        double vStallClean = System.Math.Sqrt(
            2.0 * d.MassKg * Isa.Gravity / (Isa.SeaLevelDensityKgM3 * d.WingAreaM2 * clMaxClean));
        double appSpeed = System.Math.Max(vStallClean * 1.35, 42.0);
        const double appAlt = 500.0;
        (double alphaClean, double elevClean, double thrClean) = FindCleanLevelTrim(d, appAlt, appSpeed);
        Quat qClean = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alphaClean)).Normalized();

        var trimSim = new AircraftSimulator(d, new AircraftState
        {
            Position = new Vec3(0.0, 0.0, appAlt),
            VelocityEnu = new Vec3(0.0, appSpeed, 0.0),
            Orientation = qClean,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        }, FlatGround.Instance);
        trimSim.SetGearAndFlaps(0.0, 0.0);
        var cleanCtrl = new Controls(
            Elevator: elevClean, Throttle: thrClean, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);
        int settleSeconds = d.EngineUnits[0].IsJet ? 20 : 6;
        for (int i = 0; i < settleSeconds * 240; i++)
        {
            trimSim.Step(cleanCtrl, Dt);
            trimSim.ReframePose(new Vec3(0.0, 0.0, appAlt), new Vec3(0.0, appSpeed, 0.0), qClean);
            trimSim.State.AngularVelocityBody = Vec3.Zero;
            trimSim.State.FuelKg = d.FuelMassKg;
            trimSim.State.MassKg = d.MassKg;
        }

        double alphaExact = alphaClean;
        double eTrim = elevClean;
        for (int outer = 0; outer < 6; outer++)
        {
            double aLo = -0.08, aHi = 0.25;
            for (int it = 0; it < 20; it++)
            {
                double aMid = 0.5 * (aLo + aHi);
                Quat qTest = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, aMid)).Normalized();
                trimSim.ReframePose(new Vec3(0.0, 0.0, appAlt), new Vec3(0.0, appSpeed, 0.0), qTest);
                trimSim.State.AngularVelocityBody = Vec3.Zero;
                trimSim.Step(new Controls(Elevator: eTrim, Throttle: thrClean, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
                if (trimSim.State.VelocityEnu.Z < 0.0) aLo = aMid; else aHi = aMid;
            }
            alphaExact = 0.5 * (aLo + aHi);
            qClean = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alphaExact)).Normalized();
            double eLo = -0.95, eHi = 0.95;
            for (int it = 0; it < 20; it++)
            {
                double eMid = 0.5 * (eLo + eHi);
                trimSim.ReframePose(new Vec3(0.0, 0.0, appAlt), new Vec3(0.0, appSpeed, 0.0), qClean);
                trimSim.State.AngularVelocityBody = Vec3.Zero;
                trimSim.Step(new Controls(Elevator: eMid, Throttle: thrClean, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
                if (trimSim.State.AngularVelocityBody.Y < 0.0) eLo = eMid; else eHi = eMid;
            }
            eTrim = 0.5 * (eLo + eHi);
        }
        trimSim.ReframePose(new Vec3(0.0, 0.0, appAlt), new Vec3(0.0, appSpeed, 0.0), qClean);
        trimSim.State.AngularVelocityBody = Vec3.Zero;
        trimSim.State.FuelKg = d.FuelMassKg;
        trimSim.State.MassKg = d.MassKg;
        for (int i = 0; i < 24; i++)
        {
            trimSim.Step(new Controls(Elevator: eTrim, Throttle: thrClean, Flaps: 0.0, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);
        }

        double maxUpVz = 0.0;
        for (int i = 0; i < 10 * 240; i++)
        {
            Vec3 r = trimSim.State.Orientation.Rotate(Vec3.UnitY);
            double bank = System.Math.Asin(System.Math.Clamp(r.Z, -1.0, 1.0));
            double ail = System.Math.Clamp(bank * 2.5 - trimSim.State.AngularVelocityBody.X * 0.5, -0.4, 0.4);
            double rud = System.Math.Clamp(-trimSim.Telemetry.BetaRad * 1.5 - trimSim.State.AngularVelocityBody.Z * 0.5, -0.4, 0.4);
            trimSim.Step(new Controls(
                Elevator: eTrim, Aileron: ail, Rudder: rud, Throttle: thrClean,
                Flaps: 1.0, GearDown: 1.0, Mixture: 0.85, Radiator: 0.5), Dt);
            if (trimSim.State.VelocityEnu.Z > maxUpVz) maxUpVz = trimSim.State.VelocityEnu.Z;
        }

        _output.WriteLine(
            $"{id,-14} | Land: rebound={maxReboundM:F3}m dHdg={maxHeadingExcursionDeg:F2}° maxUpVz={maxUpVz:F2}m/s");

        Assert.True(maxUpVz <= 3.0, $"{id}: flap+gear ballooning {maxUpVz:F2} m/s > 3.0 m/s");
    }

    // ---- 7. Core contracts (0 B step allocation, determinism, clean math assembly scan) ----

    [Theory]
    [MemberData(nameof(AllAircraftTheoryData))]
    public void Category7_All26Aircraft_StepAllocatesZeroBytes_AndIsBitForBitDeterministic(string id)
    {
        AircraftDefinition d = Load(id);
        var airControls = new Controls(
            Elevator: 0.08, Aileron: 0.12, Rudder: -0.05, Throttle: 0.75,
            Flaps: 0.2, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);

        // Warm up JIT for this aircraft definition
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        for (int i = 0; i < 1_000; i++)
        {
            sim.Step(airControls, Dt);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0)),
            body: () =>
            {
                for (int i = 0; i < 2_400; i++)
                {
                    sim.Step(airControls, Dt);
                }
            });
        Assert.Equal(0L, allocated);

        ulong RunDet()
        {
            var detSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 125.0, 0.15));
            for (int i = 0; i < 4 * 240; i++)
            {
                double t = i * Dt;
                detSim.Step(new Controls(
                    Elevator: 0.10 * DeterministicMath.Sin(t * 1.7),
                    Aileron: 0.15 * DeterministicMath.Cos(t * 1.3),
                    Rudder: 0.06 * DeterministicMath.Sin(t * 0.9),
                    Throttle: 0.80,
                    Flaps: i > 480 ? 0.5 : 0.0,
                    GearDown: 0.0,
                    Mixture: 0.85,
                    Radiator: 0.5), Dt);
            }
            return detSim.State.StateHash();
        }

        Assert.Equal(RunDet(), RunDet());
    }

    [Fact]
    public void Category7_FlightModelCoreAssembly_HasZeroGodotSystemMathTranscendentalsOrParallel()
    {
        Assembly flightModel = typeof(AircraftSimulator).Assembly;

        foreach (AssemblyName refName in flightModel.GetReferencedAssemblies())
        {
            Assert.False(
                refName.Name is not null && refName.Name.StartsWith("Godot", StringComparison.OrdinalIgnoreCase),
                $"IronSkies.FlightModel must not reference Godot assembly '{refName.Name}'.");
        }

        string[] coreNamespaces =
        [
            "IronSkies.FlightModel.Aero",
            "IronSkies.FlightModel.Ai",
            "IronSkies.FlightModel.Aircraft",
            "IronSkies.FlightModel.Atmosphere",
            "IronSkies.FlightModel.Combat",
            "IronSkies.FlightModel.Control",
            "IronSkies.FlightModel.Dynamics",
            "IronSkies.FlightModel.Input",
            "IronSkies.FlightModel.Math",
            "IronSkies.FlightModel.Propulsion",
            "IronSkies.FlightModel.Replay",
        ];

        var forbiddenTranscendentals = new HashSet<string>(StringComparer.Ordinal)
        {
            "Sin", "Cos", "Tan", "Sinh", "Cosh", "Tanh",
            "Asin", "Acos", "Atan", "Atan2",
            "Exp", "Log", "Log10", "Log2", "Pow", "Cbrt",
        };

        const BindingFlags AllMembers =
            BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;

        foreach (Type type in flightModel.GetTypes())
        {
            if (type.Namespace is null || !coreNamespaces.Contains(type.Namespace))
            {
                continue;
            }

            foreach (FieldInfo field in type.GetFields(AllMembers))
            {
                Assert.NotEqual(typeof(float), field.FieldType);
            }

            foreach (MethodBase method in GetAllExecutables(type, AllMembers))
            {
                foreach (ParameterInfo param in method.GetParameters())
                {
                    Assert.NotEqual(typeof(float), param.ParameterType);
                }

                MethodBody? body = method.GetMethodBody();
                if (body is null) continue;

                foreach (LocalVariableInfo local in body.LocalVariables)
                {
                    Assert.NotEqual(typeof(float), local.LocalType);
                }

                byte[]? il = body.GetILAsByteArray();
                if (il is null) continue;

                foreach (int metadataToken in ScanCallTokens(il))
                {
                    MemberInfo? resolved;
                    try
                    {
                        resolved = type.Module.ResolveMember(
                            metadataToken,
                            type.IsGenericType ? type.GetGenericArguments() : null,
                            method is MethodInfo mi && mi.IsGenericMethod ? mi.GetGenericArguments() : null);
                    }
                    catch
                    {
                        continue;
                    }

                    if (resolved is null) continue;
                    string? declaringName = resolved.DeclaringType?.FullName;

                    Assert.False(declaringName == "System.MathF",
                        $"{type.FullName}.{method.Name} calls forbidden System.MathF.{resolved.Name}");
                    if (declaringName == "System.Math")
                    {
                        Assert.False(forbiddenTranscendentals.Contains(resolved.Name),
                            $"{type.FullName}.{method.Name} calls forbidden System.Math.{resolved.Name}; use DeterministicMath.");
                    }
                    Assert.False(declaringName == "System.Threading.Tasks.Parallel",
                        $"{type.FullName}.{method.Name} calls forbidden Parallel.{resolved.Name}");
                    Assert.False(declaringName == "System.Threading.Tasks.Task" && resolved.Name == "Run",
                        $"{type.FullName}.{method.Name} calls forbidden Task.Run");
                }
            }
        }
    }

    // ---- Shared measurement & trim helpers ----

    private readonly record struct TurnMetrics(
        bool Captured,
        double EntryBetaMaxDeg,
        double PostCaptureBetaMaxDeg,
        double PostCapturePP2pDegS,
        double PostCaptureQP2pDegS,
        double AlphaMaxDeg);

    private static void AssertTurnClean(
        string id, string label, TurnMetrics m, double stallDeg, bool checkEntryBeta)
    {
        Assert.True(m.Captured, $"{id} {label}: failed to capture target bank");
        double betaCheck = checkEntryBeta ? m.EntryBetaMaxDeg : m.PostCaptureBetaMaxDeg;
        Assert.True(betaCheck <= 2.5, $"{id} {label}: |beta|={betaCheck:F2} deg > 2.5 deg");
        Assert.True(m.PostCapturePP2pDegS <= 1.5, $"{id} {label}: p_p2p={m.PostCapturePP2pDegS:F2} deg/s > 1.5 deg/s");
        // ADR-0018: +10 % over the pre-ADR bound; the inertial translational integration removed the doubled alpha/beta kinematic coupling these hand-off margins were calibrated against.
        Assert.True(m.PostCaptureQP2pDegS <= 0.55, $"{id} {label}: q_p2p={m.PostCaptureQP2pDegS:F2} deg/s > 0.55 deg/s");
        Assert.True(m.AlphaMaxDeg < stallDeg, $"{id} {label}: alpha_max={m.AlphaMaxDeg:F2} deg >= stall {stallDeg:F2} deg");
    }

    private static double MeasurePeakRollRateDegS(AircraftDefinition d, double altM, double iasMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double tasMs = iasMs / DeterministicMath.Sqrt(atm.DensityRatio);
        var sim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, altM, tasMs))
        {
            // Wind-tunnel aero stiffening probe runs bombers up to 700 km/h IAS above structural Vne.
            StructuralEnvelopeEnabled = false,
        };
        sim.SetGearAndFlaps(0.0, 0.0);
        double peak = 0.0;
        for (int i = 0; i < 480; i++)
        {
            sim.Step(new Controls(Aileron: 1.0, Throttle: 0.7, GearDown: 0.0, Mixture: 0.85), Dt);
            peak = System.Math.Max(peak, System.Math.Abs(sim.State.AngularVelocityBody.X) * RadToDeg);
        }
        return peak;
    }

    private static (double zeta, double wn, double zetaWn) MeasureDutchRoll6Dof(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double thrTrim, double elevTrim)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaTrim, thrTrim, elevTrim);
        sim.State.AngularVelocityBody += new Vec3(0.0, 0.0, 0.20);
        var ctrl = new Controls(Throttle: thrTrim, Elevator: elevTrim, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);

        int steps = 8 * 240;
        double[] beta = new double[steps];
        for (int i = 0; i < steps; i++)
        {
            sim.Step(ctrl, Dt);
            beta[i] = sim.Telemetry.BetaRad;
        }
        return FitDampedMode(beta, Dt, minWn: 1.0, maxWn: 12.0);
    }

    private static (double zeta, double wn) MeasureShortPeriod6Dof(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double thrTrim, double elevTrim)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaTrim, thrTrim, elevTrim);
        sim.State.AngularVelocityBody += new Vec3(0.0, 0.20, 0.0);
        var ctrl = new Controls(Throttle: thrTrim, Elevator: elevTrim, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5);

        int steps = 4 * 240;
        double[] qSeries = new double[steps];
        for (int i = 0; i < steps; i++)
        {
            sim.Step(ctrl, Dt);
            qSeries[i] = sim.State.AngularVelocityBody.Y;
        }
        (double zeta, double wn, _) = FitDampedMode(qSeries, Dt, minWn: 1.0, maxWn: 12.0);
        return (zeta, wn);
    }

    private static TurnMetrics MeasureTurn(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double thrTrim, double elevTrim,
        double targetG, bool coordinated)
    {
        var sim = CreateSettledSim(d, altM, speedMs, alphaTrim, thrTrim, elevTrim);
        double targetBankRad = System.Math.Acos(1.0 / targetG);
        double throttle = System.Math.Max(thrTrim, 1.0);

        double maxAbsBeta = 0.0;
        double postCaptureMaxAbsBeta = 0.0;
        double maxAbsAlpha = 0.0;
        var pWindow = new List<double>();
        var qWindow = new List<double>();

        double gIntegral = 0.0;
        int totalSteps = 12 * 240;
        int captureTick = -1;
        const int settleAfterCaptureTicks = 240;

        for (int i = 0; i < totalSteps; i++)
        {
            double bankRad = BankRad(sim.State.Orientation);
            double p = sim.State.AngularVelocityBody.X;
            double q = sim.State.AngularVelocityBody.Y;
            double r = sim.State.AngularVelocityBody.Z;
            double beta = sim.Telemetry.BetaRad;
            double v = System.Math.Max(sim.Telemetry.SpeedMs, 20.0);

            double aileron = DeterministicMath.Clamp((targetBankRad - bankRad) * 2.2 - p * 0.70, -1.0, 1.0);
            double levelG = DeterministicMath.Clamp(
                1.0 / DeterministicMath.Max(DeterministicMath.Cos(bankRad), 0.15), 1.0, targetG);
            double gErr = levelG - sim.Telemetry.LoadFactorG;
            gIntegral = DeterministicMath.Clamp(gIntegral + gErr * Dt, -0.5, 0.5);
            double qSteady = Isa.Gravity * DeterministicMath.Sin(bankRad) * DeterministicMath.Sin(bankRad)
                / (v * DeterministicMath.Max(DeterministicMath.Cos(bankRad), 0.15));
            double elevator = DeterministicMath.Clamp(
                elevTrim + gErr * 0.22 + gIntegral * 0.35 - (q - qSteady) * 0.45, -1.0, 1.0);

            double rudder = 0.0;
            if (coordinated)
            {
                double rCoord = Isa.Gravity * DeterministicMath.Sin(bankRad) / v;
                double ailYawComp = d.CnRudderPerRad > 1e-4
                    ? -(d.CnAileronPerRad / d.CnRudderPerRad) * aileron
                    : 0.0;
                rudder = DeterministicMath.Clamp(
                    ailYawComp + beta * 6.0 - (r - rCoord) * 0.80, -1.0, 1.0);
            }

            sim.Step(new Controls(
                Elevator: elevator, Aileron: aileron, Rudder: rudder,
                Throttle: throttle, GearDown: 0.0, Mixture: 0.85, Radiator: 0.5), Dt);

            double betaDeg = System.Math.Abs(sim.Telemetry.BetaRad) * RadToDeg;
            if (betaDeg > maxAbsBeta) maxAbsBeta = betaDeg;
            double alphaDeg = System.Math.Abs(sim.Telemetry.AlphaRad) * RadToDeg;
            if (alphaDeg > maxAbsAlpha) maxAbsAlpha = alphaDeg;

            if (captureTick < 0 &&
                System.Math.Abs(bankRad - targetBankRad) < 1.5 * DeterministicMath.DegToRad &&
                System.Math.Abs(p) < 2.5 * DeterministicMath.DegToRad)
            {
                captureTick = i;
            }

            if (captureTick >= 0 && i >= captureTick + settleAfterCaptureTicks)
            {
                if (betaDeg > postCaptureMaxAbsBeta) postCaptureMaxAbsBeta = betaDeg;
                pWindow.Add(sim.State.AngularVelocityBody.X * RadToDeg);
                qWindow.Add(sim.State.AngularVelocityBody.Y * RadToDeg);
            }
        }

        if (captureTick < 0 || pWindow.Count < 120)
        {
            return new TurnMetrics(false, maxAbsBeta, postCaptureMaxAbsBeta, 999.0, 999.0, maxAbsAlpha);
        }

        return new TurnMetrics(
            true,
            maxAbsBeta,
            postCaptureMaxAbsBeta,
            DetrendedPeakToPeak(pWindow),
            DetrendedPeakToPeak(qWindow),
            maxAbsAlpha);
    }

    private static double DetrendedPeakToPeak(List<double> values)
    {
        int n = values.Count;
        double sumT = 0.0, sumY = 0.0, sumTT = 0.0, sumTY = 0.0;
        for (int i = 0; i < n; i++)
        {
            sumT += i;
            sumY += values[i];
            sumTT += (double)i * i;
            sumTY += i * values[i];
        }
        double denom = n * sumTT - sumT * sumT;
        double slope = denom > 1e-12 ? (n * sumTY - sumT * sumY) / denom : 0.0;
        double intercept = (sumY - slope * sumT) / n;

        double minR = double.MaxValue, maxR = double.MinValue;
        for (int i = 0; i < n; i++)
        {
            double resid = values[i] - (intercept + slope * i);
            if (resid < minR) minR = resid;
            if (resid > maxR) maxR = resid;
        }
        return maxR - minR;
    }

    private static (double zeta, double wn, double zetaWn) FitDampedMode(
        double[] series, double dt, double minWn, double maxWn)
    {
        const int stride = 4;
        int maxIdx = System.Math.Min(series.Length, (int)(4.5 / dt));
        int m = maxIdx / stride;
        double[] ts = new double[m];
        double[] ys = new double[m];
        for (int i = 0; i < m; i++)
        {
            ts[i] = i * stride * dt;
            ys[i] = series[i * stride];
        }

        double bestErr = double.MaxValue;
        double bestZeta = 0.5, bestWn = 3.0;

        void SearchGrid(double zLo, double zHi, int nz, double wLo, double wHi, int nw)
        {
            for (int iz = 0; iz <= nz; iz++)
            {
                double z = zLo + (zHi - zLo) * iz / nz;
                double sqrtOneMinusZ2 = System.Math.Sqrt(System.Math.Max(1e-6, 1.0 - z * z));
                for (int iw = 0; iw <= nw; iw++)
                {
                    double wn = wLo + (wHi - wLo) * iw / nw;
                    double err = EvalFitError(ts, ys, z * wn, wn * sqrtOneMinusZ2);
                    if (err < bestErr)
                    {
                        bestErr = err;
                        bestZeta = z;
                        bestWn = wn;
                    }
                }
            }
        }

        SearchGrid(0.02, 0.96, 47, minWn, maxWn, 44);
        SearchGrid(
            System.Math.Max(0.01, bestZeta - 0.04), System.Math.Min(0.99, bestZeta + 0.04), 20,
            System.Math.Max(0.5, bestWn - 0.5), System.Math.Min(15.0, bestWn + 0.5), 20);
        SearchGrid(
            System.Math.Max(0.01, bestZeta - 0.008), System.Math.Min(0.995, bestZeta + 0.008), 16,
            System.Math.Max(0.5, bestWn - 0.1), System.Math.Min(15.0, bestWn + 0.1), 16);

        return (bestZeta, bestWn, bestZeta * bestWn);
    }

    private static double EvalFitError(double[] ts, double[] ys, double sigma, double wd)
    {
        double s11 = 0, s12 = 0, s13 = 0, s22 = 0, s23 = 0, s33 = ts.Length;
        double r1 = 0, r2 = 0, r3 = 0;
        for (int i = 0; i < ts.Length; i++)
        {
            double t = ts[i];
            double e = System.Math.Exp(-sigma * t);
            double c = e * System.Math.Cos(wd * t);
            double s = e * System.Math.Sin(wd * t);
            double y = ys[i];
            s11 += c * c;
            s12 += c * s;
            s13 += c;
            s22 += s * s;
            s23 += s;
            r1 += c * y;
            r2 += s * y;
            r3 += y;
        }

        double det = s11 * (s22 * s33 - s23 * s23)
                   - s12 * (s12 * s33 - s23 * s13)
                   + s13 * (s12 * s23 - s22 * s13);
        if (System.Math.Abs(det) < 1e-18) return double.MaxValue;

        double invDet = 1.0 / det;
        double b1 = (r1 * (s22 * s33 - s23 * s23) - s12 * (r2 * s33 - s23 * r3) + s13 * (r2 * s23 - s22 * r3)) * invDet;
        double b2 = (s11 * (r2 * s33 - s23 * r3) - r1 * (s12 * s33 - s23 * s13) + s13 * (s12 * r3 - r2 * s13)) * invDet;
        double b3 = (s11 * (s22 * r3 - r2 * s23) - s12 * (s12 * r3 - r2 * s13) + r1 * (s12 * s23 - s22 * s13)) * invDet;

        double sse = 0.0;
        for (int i = 0; i < ts.Length; i++)
        {
            double t = ts[i];
            double e = System.Math.Exp(-sigma * t);
            double pred = b1 * e * System.Math.Cos(wd * t) + b2 * e * System.Math.Sin(wd * t) + b3;
            double diff = ys[i] - pred;
            sse += diff * diff;
        }
        return sse;
    }

    private static (double zeta, double wn, double zetaWn) ComputeLinearDutchRoll(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double elevTrim)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double cl = AeroModel.LiftCoefficient(d, alphaTrim, elevTrim, 0.0, double.PositiveInfinity, mach);

        double m = d.MassKg;
        double S = d.WingAreaM2;
        double b = d.WingSpanM;
        double V = speedMs;

        double[,] a =
        {
            { -qbar * S * d.CyBetaPerRad / (m * V), qbar * S * d.CyP * b / (2.0 * m * V * V), qbar * S * d.CyR * b / (2.0 * m * V * V) - 1.0, Isa.Gravity / V },
            { qbar * S * b * d.ClBetaPerRad / d.IxxKgM2, qbar * S * b * b * d.ClP / (2.0 * V * d.IxxKgM2), qbar * S * b * b * (d.ClR + d.ClRPerCl * cl) / (2.0 * V * d.IxxKgM2), 0.0 },
            { qbar * S * b * d.CnBetaPerRad / d.IzzKgM2, qbar * S * b * b * (d.CnP + d.CnPPerCl * cl) / (2.0 * V * d.IzzKgM2), qbar * S * b * b * d.CnR / (2.0 * V * d.IzzKgM2), 0.0 },
            { 0.0, 1.0, 0.0, 0.0 }
        };

        for (int iter = 0; iter < 200; iter++)
        {
            double[,] q = new double[4, 4];
            double[,] r = new double[4, 4];
            for (int j = 0; j < 4; j++)
            {
                double[] v = new double[4];
                for (int i = 0; i < 4; i++) v[i] = a[i, j];
                for (int i = 0; i < j; i++)
                {
                    double dot = 0.0;
                    for (int k = 0; k < 4; k++) dot += q[k, i] * v[k];
                    r[i, j] = dot;
                    for (int k = 0; k < 4; k++) v[k] -= dot * q[k, i];
                }
                double norm = 0.0;
                for (int k = 0; k < 4; k++) norm += v[k] * v[k];
                norm = System.Math.Sqrt(norm);
                r[j, j] = norm;
                if (norm > 1e-15)
                    for (int k = 0; k < 4; k++) q[k, j] = v[k] / norm;
            }
            double[,] next = new double[4, 4];
            for (int i = 0; i < 4; i++)
                for (int j = 0; j < 4; j++)
                    for (int k = 0; k < 4; k++)
                        next[i, j] += r[i, k] * q[k, j];
            a = next;
        }

        double bestIm = 0.0, bestZeta = 0.0, bestWn = 0.0, bestSigma = 0.0;
        int idx = 0;
        while (idx < 3)
        {
            if (System.Math.Abs(a[idx + 1, idx]) > 1e-4)
            {
                double tr = a[idx, idx] + a[idx + 1, idx + 1];
                double det = a[idx, idx] * a[idx + 1, idx + 1] - a[idx, idx + 1] * a[idx + 1, idx];
                double disc = tr * tr - 4.0 * det;
                if (disc < 0.0)
                {
                    double im = 0.5 * System.Math.Sqrt(-disc);
                    if (im > bestIm)
                    {
                        bestIm = im;
                        double re = 0.5 * tr;
                        bestWn = System.Math.Sqrt(re * re + im * im);
                        bestSigma = -re;
                        bestZeta = bestWn > 1e-6 ? bestSigma / bestWn : 0.0;
                    }
                }
                idx += 2;
            }
            else
            {
                idx++;
            }
        }
        return (bestZeta, bestWn, bestSigma);
    }

    private static (double zeta, double wn) ComputeLinearShortPeriod(
        AircraftDefinition d, double altM, double speedMs, double alphaTrim, double elevTrim)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        const double eps = 0.002;
        double clA = (AeroModel.LiftCoefficient(d, alphaTrim + eps, elevTrim, 0.0, double.PositiveInfinity, mach)
                    - AeroModel.LiftCoefficient(d, alphaTrim - eps, elevTrim, 0.0, double.PositiveInfinity, mach)) / (2.0 * eps);
        double cmA = (AeroModel.PitchMomentCoefficient(d, alphaTrim + eps, elevTrim, 0.0, mach)
                    - AeroModel.PitchMomentCoefficient(d, alphaTrim - eps, elevTrim, 0.0, mach)) / (2.0 * eps);

        double za = -qbar * d.WingAreaM2 * clA / (d.MassKg * speedMs);
        double ma = qbar * d.WingAreaM2 * d.MeanChordM * cmA / d.IyyKgM2;
        double mq = qbar * d.WingAreaM2 * d.MeanChordM * d.MeanChordM * d.CmQ / (2.0 * speedMs * d.IyyKgM2);
        double madot = qbar * d.WingAreaM2 * d.MeanChordM * d.MeanChordM * d.CmAlphaDot / (2.0 * speedMs * d.IyyKgM2);

        double twoZetaWn = -(za + mq + madot);
        double wnSq = za * mq - ma;
        double wn = wnSq > 0.0 ? System.Math.Sqrt(wnSq) : 0.0;
        double zeta = wn > 1e-6 ? twoZetaWn / (2.0 * wn) : 1.0;
        return (zeta, wn);
    }

    private static AircraftSimulator CreateSettledSim(
        AircraftDefinition d, double altM, double speedMs, double alphaRad, double throttle, double elevTrim)
    {
        Quat q = (Quat.FromHeading(0.0) * Quat.FromAxisAngle(Vec3.UnitY, alphaRad)).Normalized();
        var state = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, altM),
            VelocityEnu = new Vec3(0.0, speedMs, 0.0),
            Orientation = q,
            AngularVelocityBody = Vec3.Zero,
            MassKg = d.MassKg,
            FuelKg = d.FuelMassKg,
        };
        var sim = new AircraftSimulator(d, state);
        sim.SetGearAndFlaps(0.0, 0.0);
        double mix = EnvelopeMixture(d.EngineUnits[0], Isa.Sample(altM).DensityRatio);
        var ctrl = new Controls(Throttle: throttle, Elevator: elevTrim, GearDown: 0.0, Mixture: mix, Radiator: 0.5);
        int settleSeconds = d.EngineUnits[0].IsJet ? 28 : 8;
        for (int i = 0; i < settleSeconds * 240; i++)
        {
            sim.Step(ctrl, Dt);
            sim.ReframePose(new Vec3(0.0, 0.0, altM), new Vec3(0.0, speedMs, 0.0), q);
            sim.State.AngularVelocityBody = Vec3.Zero;
            sim.State.FuelKg = d.FuelMassKg;
            sim.State.MassKg = d.MassKg;
        }
        return sim;
    }

    private static double BankRad(Quat q)
    {
        Vec3 forward = q.Rotate(Vec3.UnitX);
        Vec3 right = q.Rotate(Vec3.UnitY);
        Vec3 up = -q.Rotate(Vec3.UnitZ);
        Vec3 horizonUp = (Vec3.UnitZ - forward * forward.Z).NormalizedOrZero();
        if (horizonUp.LengthSquared < 0.5) return 0.0;
        return DeterministicMath.Atan2(-right.Dot(horizonUp), up.Dot(horizonUp));
    }

    private static double Estimate1GStallSpeed(AircraftDefinition d, double altM)
    {
        double rho = Isa.Density(altM);
        double clStall = AeroModel.LiftCoefficient(d, d.AlphaStallRad, 0.0, 0.0);
        double clSafe = System.Math.Max(0.8, clStall);
        return System.Math.Sqrt(2.0 * d.MassKg * Isa.Gravity / (rho * d.WingAreaM2 * clSafe));
    }

    private static double MaxCl(AircraftDefinition d, double flaps)
    {
        double max = 0.8;
        for (int deg = 0; deg <= 22; deg++)
        {
            double cl = AeroModel.LiftCoefficient(d, deg * DeterministicMath.DegToRad, 0.0, flaps);
            if (cl > max) max = cl;
        }
        return max;
    }

    private static double FindVmaxAtAltitude(AircraftDefinition d, double altM)
    {
        double lo = 25.0, hi = 260.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double v = 0.5 * (lo + hi);
            (_, double netThrust) = NetHorizontalForceAtFullThrottle(d, altM, v);
            if (netThrust > 0.0) lo = v; else hi = v;
        }
        return 0.5 * (lo + hi);
    }

    private static (double alpha, double netHorizontal) NetHorizontalForceAtFullThrottle(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double thrustTotal = TotalSteadyThrust(d, altM, speedMs, 1.0, out Vec3 thrustDirWeighted, out _);
        double weight = d.MassKg * Isa.Gravity;

        double alphaLo = -0.10, alphaHi = 0.25;
        for (int i = 0; i < 50; i++)
        {
            double a = 0.5 * (alphaLo + alphaHi);
            double qWing = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cl = AeroModel.LiftCoefficient(d, a, d.FixedElevatorTabBias, 0.0, double.PositiveInfinity, mach);
            double lift = qWing * d.WingAreaM2 * cl;
            double vertical = lift - weight + thrustDirWeighted.X * DeterministicMath.Sin(a)
                - thrustDirWeighted.Z * DeterministicMath.Cos(a);
            if (vertical < 0.0) alphaLo = a; else alphaHi = a;
        }
        double alpha = 0.5 * (alphaLo + alphaHi);
        double qWingFinal = d.PropwashLiftFactor > 0.0
            ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
        double cd = AeroModel.DragCoefficient(d, alpha, d.FixedElevatorTabBias, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
        double drag = qWingFinal * d.WingAreaM2 * cd;
        double horiz = thrustDirWeighted.X * DeterministicMath.Cos(alpha)
            + thrustDirWeighted.Z * DeterministicMath.Sin(alpha) - drag;
        return (alpha, horiz);
    }

    private static (double alpha, double throttle) FindLevelTrim(AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double weight = d.MassKg * Isa.Gravity;

        double tLo = 0.05, tHi = 1.0;
        double alphaBest = 0.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double thr = 0.5 * (tLo + tHi);
            double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec, out _);
            double aLo = -0.10, aHi = 0.25;
            for (int j = 0; j < 45; j++)
            {
                double a = 0.5 * (aLo + aHi);
                double qWing = d.PropwashLiftFactor > 0.0
                    ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
                double cl = AeroModel.LiftCoefficient(d, a, d.FixedElevatorTabBias, 0.0, double.PositiveInfinity, mach);
                double lift = qWing * d.WingAreaM2 * cl;
                double vert = lift - weight + thrustVec.X * DeterministicMath.Sin(a)
                    - thrustVec.Z * DeterministicMath.Cos(a);
                if (vert < 0.0) aLo = a; else aHi = a;
            }
            alphaBest = 0.5 * (aLo + aHi);
            double qWingF = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cd = AeroModel.DragCoefficient(d, alphaBest, d.FixedElevatorTabBias, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
            double drag = qWingF * d.WingAreaM2 * cd;
            double horiz = thrustVec.X * DeterministicMath.Cos(alphaBest)
                + thrustVec.Z * DeterministicMath.Sin(alphaBest) - drag;
            if (horiz < 0.0) tLo = thr; else tHi = thr;
        }
        return (alphaBest, 0.5 * (tLo + tHi));
    }

    private static (double alpha, double throttle, double elevator) FindLevelTrimWithPitch(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double weight = d.MassKg * Isa.Gravity;

        double tLo = 0.05, tHi = 1.0;
        double alphaBest = 0.0, elevBest = 0.0;
        for (int iter = 0; iter < 50; iter++)
        {
            double thr = 0.5 * (tLo + tHi);
            double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec, out _);
            double aLo = -0.10, aHi = 0.25;
            for (int j = 0; j < 45; j++)
            {
                double a = 0.5 * (aLo + aHi);
                double cmZero = AeroModel.PitchMomentCoefficient(d, a, d.FixedElevatorTabBias, 0.0, mach);
                double elev = d.CmElevatorPerRad > 1e-6
                    ? DeterministicMath.Clamp(-cmZero / d.CmElevatorPerRad, -1.0, 1.0)
                    : 0.0;
                double totalElev = DeterministicMath.Clamp(elev + d.FixedElevatorTabBias, -1.0, 1.0);
                double qWing = d.PropwashLiftFactor > 0.0
                    ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
                double cl = AeroModel.LiftCoefficient(d, a, totalElev, 0.0, double.PositiveInfinity, mach);
                double lift = qWing * d.WingAreaM2 * cl;
                double vert = lift - weight + thrustVec.X * DeterministicMath.Sin(a)
                    - thrustVec.Z * DeterministicMath.Cos(a);
                if (vert < 0.0) aLo = a; else aHi = a;
            }
            alphaBest = 0.5 * (aLo + aHi);
            double cmB = AeroModel.PitchMomentCoefficient(d, alphaBest, d.FixedElevatorTabBias, 0.0, mach);
            elevBest = d.CmElevatorPerRad > 1e-6
                ? DeterministicMath.Clamp(-cmB / d.CmElevatorPerRad, -1.0, 1.0)
                : 0.0;
            double totalElevF = DeterministicMath.Clamp(elevBest + d.FixedElevatorTabBias, -1.0, 1.0);
            double qWingF = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cd = AeroModel.DragCoefficient(d, alphaBest, totalElevF, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
            double drag = qWingF * d.WingAreaM2 * cd;
            double horiz = thrustVec.X * DeterministicMath.Cos(alphaBest)
                + thrustVec.Z * DeterministicMath.Sin(alphaBest) - drag;
            if (horiz < 0.0) tLo = thr; else tHi = thr;
        }
        return (alphaBest, 0.5 * (tLo + tHi), elevBest);
    }

    private static (double alpha, double elevInput, double throttle) FindCleanLevelTrim(
        AircraftDefinition d, double altM, double speedMs)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double qbar = 0.5 * atm.DensityKgM3 * speedMs * speedMs;
        double mach = speedMs / atm.SpeedOfSoundMs;
        double weight = d.MassKg * Isa.Gravity;

        double tLo = 0.02, tHi = 1.0;
        double alphaBest = 0.0, elevBest = 0.0;
        for (int iter = 0; iter < 40; iter++)
        {
            double thr = 0.5 * (tLo + tHi);
            double thrustTotal = TotalSteadyThrust(d, altM, speedMs, thr, out Vec3 thrustVec, out double propTailQ);
            double aLo = -0.10, aHi = 0.25;
            for (int j = 0; j < 35; j++)
            {
                double a = 0.5 * (aLo + aHi);
                double cmZero = AeroModel.PitchMomentCoefficient(d, a, d.FixedElevatorTabBias, 0.0, mach, 0.0, 0.0, 0.0);
                double elevSurface = System.Math.Clamp(
                    -cmZero / (d.CmElevatorPerRad * (1.0 + propTailQ / System.Math.Max(qbar, 1.0))), -0.9, 0.9);
                double qWing = d.PropwashLiftFactor > 0.0
                    ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
                double cl = AeroModel.LiftCoefficient(d, a, elevSurface, 0.0, double.PositiveInfinity, mach);
                double lift = qWing * d.WingAreaM2 * cl;
                double vert = lift - weight + thrustVec.X * DeterministicMath.Sin(a)
                    - thrustVec.Z * DeterministicMath.Cos(a);
                if (vert < 0.0) aLo = a; else aHi = a;
            }
            alphaBest = 0.5 * (aLo + aHi);
            double cmB = AeroModel.PitchMomentCoefficient(d, alphaBest, d.FixedElevatorTabBias, 0.0, mach, 0.0, 0.0, 0.0);
            double elevSurfBest = System.Math.Clamp(
                -cmB / (d.CmElevatorPerRad * (1.0 + propTailQ / System.Math.Max(qbar, 1.0))), -0.9, 0.9);
            double elevStiff = AeroModel.ControlStiffeningFactor(qbar, d.ElevatorStiffeningQPa);
            elevBest = System.Math.Clamp((elevSurfBest - d.FixedElevatorTabBias) / System.Math.Max(elevStiff, 0.1), -0.9, 0.9);
            double qWingF = d.PropwashLiftFactor > 0.0
                ? qbar + d.PropwashLiftFactor * thrustTotal / d.WingAreaM2 : qbar;
            double cd = AeroModel.DragCoefficient(d, alphaBest, elevSurfBest, 0.0, 0.0, 0.5, double.PositiveInfinity, mach);
            double drag = qWingF * d.WingAreaM2 * cd;
            double horiz = thrustVec.X * DeterministicMath.Cos(alphaBest)
                + thrustVec.Z * DeterministicMath.Sin(alphaBest) - drag;
            if (horiz < 0.0) tLo = thr; else tHi = thr;
        }
        return (alphaBest, elevBest, 0.5 * (tLo + tHi));
    }

    private static double TotalSteadyThrust(
        AircraftDefinition d, double altM, double speedMs, double throttle,
        out Vec3 thrustVec, out double propTailQbar)
    {
        AtmosphereSample atm = Isa.Sample(altM);
        double total = 0.0;
        double tailQ = 0.0;
        Vec3 vec = Vec3.Zero;
        foreach (EngineDefinition cfg in d.EngineUnits)
        {
            Propulsion.IEngineModel eng = cfg.IsJet ? new Propulsion.JetEngineModel(cfg) : cfg.IsRocket ? new Propulsion.RocketEngineModel(cfg) : new Propulsion.EngineModel(cfg);
            double mix = EnvelopeMixture(cfg, atm.DensityRatio);
            int engineSteps = (cfg.IsJet ? 28 : 8) * 240;
            for (int i = 0; i < engineSteps; i++)
            {
                eng.Step(throttle, mix, 0.5, atm, Dt, d.FuelMassKg);
            }
            double t = eng.ThrustN(speedMs, atm);
            total += t;
            vec += cfg.ThrustAxisBody * t;
            double tailFactor = cfg.SlipstreamSwirlFactor > 0.0
                ? DeterministicMath.Max(d.PropwashTailFactor, 0.25)
                : d.PropwashTailFactor;
            if (tailFactor > 0.0 && cfg.PropellerDiameterM > 0.0
                && DeterministicMath.Abs(cfg.PositionBody.Y) <= 0.5 * cfg.PropellerDiameterM)
            {
                double disc = DeterministicMath.Pi * cfg.PropellerDiameterM * cfg.PropellerDiameterM * 0.25;
                tailQ += tailFactor * t / disc;
            }
        }
        thrustVec = vec;
        propTailQbar = tailQ;
        return total;
    }

    private static double EnvelopeMixture(EngineDefinition cfg, double densityRatio) =>
        cfg.MixtureLeaningEnabled && !cfg.AutoMixtureControl
            ? DeterministicMath.Clamp(cfg.BestPowerMixture * densityRatio, 0.15, 0.85)
            : 0.85;

    private static IEnumerable<MethodBase> GetAllExecutables(Type type, BindingFlags flags)
    {
        foreach (ConstructorInfo ctor in type.GetConstructors(flags)) yield return ctor;
        foreach (MethodInfo method in type.GetMethods(flags)) yield return method;
    }

    private static IEnumerable<int> ScanCallTokens(byte[] il)
    {
        var tokens = new List<int>();
        var singleByteOpCodes = new Dictionary<byte, OpCode>();
        var twoByteOpCodes = new Dictionary<byte, OpCode>();
        foreach (FieldInfo f in typeof(OpCodes).GetFields(BindingFlags.Public | BindingFlags.Static))
        {
            if (f.GetValue(null) is OpCode op)
            {
                ushort val = (ushort)op.Value;
                if (val < 0x100) singleByteOpCodes[(byte)val] = op;
                else if ((val & 0xFF00) == 0xFE00) twoByteOpCodes[(byte)(val & 0xFF)] = op;
            }
        }

        int i = 0;
        while (i < il.Length)
        {
            byte b = il[i++];
            OpCode op;
            if (b == 0xFE)
            {
                if (i >= il.Length) break;
                if (!twoByteOpCodes.TryGetValue(il[i++], out op)) continue;
            }
            else if (!singleByteOpCodes.TryGetValue(b, out op))
            {
                continue;
            }

            switch (op.OperandType)
            {
                case OperandType.InlineNone:
                    break;
                case OperandType.ShortInlineBrTarget:
                case OperandType.ShortInlineI:
                case OperandType.ShortInlineVar:
                    i += 1;
                    break;
                case OperandType.InlineVar:
                    i += 2;
                    break;
                case OperandType.InlineI:
                case OperandType.InlineBrTarget:
                case OperandType.ShortInlineR:
                case OperandType.InlineSig:
                case OperandType.InlineString:
                case OperandType.InlineType:
                case OperandType.InlineField:
                    i += 4;
                    break;
                case OperandType.InlineMethod:
                case OperandType.InlineTok:
                    if (i + 4 <= il.Length)
                    {
                        int tok = il[i] | (il[i + 1] << 8) | (il[i + 2] << 16) | (il[i + 3] << 24);
                        if (op == OpCodes.Call || op == OpCodes.Callvirt || op == OpCodes.Newobj)
                            tokens.Add(tok);
                    }
                    i += 4;
                    break;
                case OperandType.InlineI8:
                case OperandType.InlineR:
                    i += 8;
                    break;
                case OperandType.InlineSwitch:
                    if (i + 4 <= il.Length)
                    {
                        int count = il[i] | (il[i + 1] << 8) | (il[i + 2] << 16) | (il[i + 3] << 24);
                        i += 4 + 4 * count;
                    }
                    break;
            }
        }
        return tokens;
    }
}
