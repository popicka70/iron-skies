using System;
using System.IO;
using IronSkies.FlightModel.Aero;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Input;
using IronSkies.FlightModel.Math;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class FlapDragAndFleetDifferentiationTests
{
    private static string AircraftDir()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "aircraft")))
        {
            dir = dir.Parent;
        }
        return Path.Combine(
            dir?.FullName ?? throw new DirectoryNotFoundException("Could not locate repo root."),
            "game", "assets", "aircraft");
    }

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AircraftDir(), id));

    private static double SolveAlphaForCl(AircraftDefinition d, double targetCl, double flaps)
    {
        double lo = -10.0 * DeterministicMath.DegToRad;
        double hi = 18.0 * DeterministicMath.DegToRad;
        for (int i = 0; i < 48; i++)
        {
            double mid = 0.5 * (lo + hi);
            double cl = AeroModel.LiftCoefficient(d, mid, 0.0, flaps);
            if (cl < targetCl) lo = mid;
            else hi = mid;
        }
        return 0.5 * (lo + hi);
    }

    [Fact]
    public void AllFlappedAircraft_FullFlapsProduceSubstantialPositiveNetBrakingAt1gApproach()
    {
        string root = AircraftDir();
        int checkedCount = 0;
        foreach (string dir in Directory.GetDirectories(root))
        {
            string jsonPath = Path.Combine(dir, "aircraft.json");
            if (!File.Exists(jsonPath)) continue;
            AircraftDefinition d = AircraftLoader.LoadFromDirectory(dir);
            if (!FlapControlModel.HasFlaps(d)) continue;
            checkedCount++;

            double speed = d.VfeFlapsMs > 10.0 ? d.VfeFlapsMs * 0.80 : 55.0;
            double q = 0.5 * Isa.Sample(0.0).DensityKgM3 * speed * speed;
            double clReq = (d.MassKg * Isa.Gravity) / (q * d.WingAreaM2);

            double alphaClean = SolveAlphaForCl(d, clReq, flaps: 0.0);
            double alphaFlapped = SolveAlphaForCl(d, clReq, flaps: 1.0);
            double cdClean = AeroModel.DragCoefficient(d, alphaClean, 0.0, flaps: 0.0, gear: 0.0, radiator: 0.5);
            double cdFlapped = AeroModel.DragCoefficient(d, alphaFlapped, 0.0, flaps: 1.0, gear: 0.0, radiator: 0.5);
            double deltaCd = cdFlapped - cdClean;
            double netDecelMs2 = q * d.WingAreaM2 * deltaCd / d.MassKg;

            Assert.True(deltaCd >= 0.050,
                $"{d.Id}: expected positive net flap ΔC_D >= 0.050 at 1g approach ({speed:F1} m/s), got {deltaCd:F4}");
            Assert.True(netDecelMs2 >= 0.50,
                $"{d.Id}: expected noticeable flap braking >= 0.50 m/s² at {speed:F1} m/s, got {netDecelMs2:F3} m/s²");
        }

        Assert.Equal(46, checkedCount);
    }

    [Fact]
    public void FlapDragFix_IsBitIdenticalWhenFlapsZero()
    {
        AircraftDefinition d = Load("spitfire-mk9");
        double alpha = 4.0 * DeterministicMath.DegToRad;
        double cd = AeroModel.DragCoefficient(d, alpha, 0.0, flaps: 0.0, gear: 0.0, radiator: 0.5);
        double expected = d.Table!.CdAt(alpha, 0.0) + d.CdRadiator * 0.5;
        Assert.Equal(expected, cd);
    }

    [Fact]
    public void FlapControlModel_DistinguishesNoFlaps_TwoStage_AndThreeStage_AndOverspeed()
    {
        AircraftDefinition po2 = Load("po2");
        Assert.False(FlapControlModel.HasFlaps(po2));
        Assert.Equal(0.0, FlapControlModel.NextFlapTarget(po2, 0.0, out FlapDetentKind po2Detent));
        Assert.Equal(FlapDetentKind.None, po2Detent);

        AircraftDefinition spit = Load("spitfire-mk9");
        Assert.True(FlapControlModel.UsesTwoPositionFlaps(spit));
        double t1 = FlapControlModel.NextFlapTarget(spit, 0.0, out FlapDetentKind d1);
        Assert.Equal(1.0, t1);
        Assert.Equal(FlapDetentKind.Landing, d1);
        double t2 = FlapControlModel.NextFlapTarget(spit, t1, out FlapDetentKind d2);
        Assert.Equal(0.0, t2);
        Assert.Equal(FlapDetentKind.Up, d2);

        AircraftDefinition bf109 = Load("bf109-g6");
        Assert.False(FlapControlModel.UsesTwoPositionFlaps(bf109));
        double b1 = FlapControlModel.NextFlapTarget(bf109, 0.0, out FlapDetentKind bd1);
        Assert.Equal(FlapControlModel.TakeoffDetentFraction, b1);
        Assert.Equal(FlapDetentKind.Takeoff, bd1);
        double b2 = FlapControlModel.NextFlapTarget(bf109, b1, out FlapDetentKind bd2);
        Assert.Equal(1.0, b2);
        Assert.Equal(FlapDetentKind.Landing, bd2);
        double b3 = FlapControlModel.NextFlapTarget(bf109, b2, out FlapDetentKind bd3);
        Assert.Equal(0.0, b3);
        Assert.Equal(FlapDetentKind.Up, bd3);

        Assert.False(FlapControlModel.IsFlapOverspeed(bf109.VfeFlapsMs * 0.85, bf109, 1.0));
        Assert.True(FlapControlModel.IsFlapOverspeed(bf109.VfeFlapsMs * 0.98, bf109, 1.0));
        Assert.False(FlapControlModel.IsFlapOverspeed(bf109.VfeFlapsMs * 1.20, bf109, 0.0));
    }

    [Fact]
    public void FleetHandlingDifferentiation_CoversStickTaus_Track_Oleo_AndPFactor()
    {
        AircraftDefinition i16 = Load("i16");
        AircraftDefinition spit9 = Load("spitfire-mk9");
        AircraftDefinition spit14 = Load("spitfire-mk14");
        AircraftDefinition bf109f2 = Load("bf109-f2");
        AircraftDefinition bf109k4 = Load("bf109-k4");
        AircraftDefinition hurricane = Load("hurricane-mk2b");
        AircraftDefinition lancaster = Load("lancaster-b1");

        // Inertia-scaled stick response: agile fighter << heavy 4-engine bomber.
        StickAxisTaus i16Tau = StickResponse.ComputeAxisTaus(i16);
        StickAxisTaus spitTau = StickResponse.ComputeAxisTaus(spit9);
        StickAxisTaus lancTau = StickResponse.ComputeAxisTaus(lancaster);
        Assert.True(i16Tau.AileronTauSeconds < spitTau.AileronTauSeconds);
        Assert.True(spitTau.AileronTauSeconds * 2.0 < lancTau.AileronTauSeconds);
        Assert.True(spitTau.ElevatorTauSeconds * 1.8 < lancTau.ElevatorTauSeconds);

        // Historical Bf 109 F-2/K-4 narrow splayed track (~1.97 m) vs Hurricane wide track (2.44 m).
        double bf109f2Track = DeterministicMath.Abs(bf109f2.GearLegs[0].ContactBody.Y) * 2.0;
        double bf109k4Track = DeterministicMath.Abs(bf109k4.GearLegs[0].ContactBody.Y) * 2.0;
        double hurricaneTrack = DeterministicMath.Abs(hurricane.GearLegs[0].ContactBody.Y) * 2.0;
        Assert.InRange(bf109f2Track, 1.90, 2.05);
        Assert.InRange(bf109k4Track, 1.90, 2.05);
        Assert.True(hurricaneTrack > bf109f2Track + 0.40);

        // Class-differentiated oleo rebound damping (grass-friendly Hurricane vs crisp Bf 109 F-2).
        Assert.True(hurricane.GearLegs[0].ReboundDampingMultiplier > bf109f2.GearLegs[0].ReboundDampingMultiplier + 0.8);

        // Spitfire Mk IX / XIV P-factor outlier resolved.
        Assert.True(spit9.PFactorStrength >= 0.40);
        Assert.True(spit14.PFactorStrength >= 0.45);
    }
}
