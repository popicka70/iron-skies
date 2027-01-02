using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;

namespace IronSkies.FlightModel.Tests;

public class MaritimeConvoyAndAvoidanceTests
{
    private static string VehiclesPath()
    {
        string dir = AppContext.BaseDirectory;
        for (int i = 0; i < 8; i++)
        {
            string candidate = Path.Combine(dir, "game", "assets", "vehicles", "vessels.json");
            if (File.Exists(candidate))
            {
                return candidate;
            }

            DirectoryInfo? parent = Directory.GetParent(dir);
            if (parent is null)
            {
                break;
            }

            dir = parent.FullName;
        }

        throw new FileNotFoundException("Could not locate game/assets/vehicles/vessels.json");
    }

    private static MaritimeVesselCatalog LoadCatalog() => MaritimeVesselCatalog.LoadFromFile(VehiclesPath());

    [Fact]
    public void ConvoyFormation_ScalesWithShipLength_AndReducesColumnsInNarrowChannels()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec freighter = catalog.GetRequired("freighter");
        MaritimeVesselSpec tanker = catalog.GetRequired("oil-tanker");
        MaritimeVesselSpec dd = catalog.GetRequired("destroyer");

        // Open ocean: 8 tankers (159.6 m) form 3 columns with wide row/column/flank separation.
        ConvoyFormationLayout wide = MaritimeConvoyFormation.ComputeConvoyLayout(
            merchantCount: 8, maxMerchantLenM: tanker.LengthM, maxEscortLenM: dd.LengthM, channelWidthM: 6000.0);
        Assert.Equal(3, wide.Columns);
        Assert.True(wide.RowSpacingM >= 520.0 && wide.RowSpacingM >= tanker.LengthM * 3.8);
        Assert.True(wide.ColumnSpacingM >= 480.0 && wide.ColumnSpacingM >= tanker.LengthM * 3.2);
        Assert.True(wide.FlankScreenOffsetM > wide.ColumnSpacingM + 550.0);
        Assert.True(wide.VanLeadOffsetM >= 600.0);

        // Narrow channels step columns down 3 -> 2 -> 1.
        ConvoyFormationLayout medium = MaritimeConvoyFormation.ComputeConvoyLayout(
            merchantCount: 8, maxMerchantLenM: freighter.LengthM, maxEscortLenM: dd.LengthM, channelWidthM: 1200.0);
        Assert.Equal(2, medium.Columns);
        ConvoyFormationLayout narrow = MaritimeConvoyFormation.ComputeConvoyLayout(
            merchantCount: 8, maxMerchantLenM: freighter.LengthM, maxEscortLenM: dd.LengthM, channelWidthM: 700.0);
        Assert.Equal(1, narrow.Columns);

        double minSep = MaritimeConvoyFormation.MinSafeSeparationM(freighter, tanker);
        Assert.True(minSep > freighter.LengthM + tanker.LengthM);
        Assert.True(MaritimeConvoyFormation.ComputePatrolLineAheadSpacingM(dd.LengthM) >= 550.0);
    }

    [Fact]
    public void CollisionAvoidance_HandlesHeadOnCrossingCrippledAndShoreGuard_ZeroAlloc()
    {
        MaritimeVesselCatalog catalog = LoadCatalog();
        MaritimeVesselSpec freighterSpec = catalog.GetRequired("freighter");

        // 1. COLREGs Rule 14: Head-on encounter at cruising speed -> both steer starboard (+rudderBias).
        var a = new MaritimeVesselSim(1, freighterSpec, 0.0, 0.0, headingRad: 0.0);
        var b = new MaritimeVesselSim(2, freighterSpec, 10.0, 950.0, headingRad: DeterministicMath.Pi);
        var stepFwd = new MaritimeControlInput(Throttle: 0.8, Rudder: 0.0);
        for (int i = 0; i < 650; i++)
        {
            a.Step(in stepFwd, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            b.Step(in stepFwd, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
        }

        var headOnList = new List<MaritimeVesselSim> { a, b };
        MaritimeCollisionAvoidance.ComputeAvoidance(a, headOnList, portClear: true, starboardClear: true, out double biasA, out _);
        Assert.True(biasA > 0.25, $"Expected head-on starboard bias > 0.25, got {biasA:F3}");

        // Shore-whisker guard prevents steering into blocked starboard bank (redirects port).
        MaritimeCollisionAvoidance.ComputeAvoidance(a, headOnList, portClear: true, starboardClear: false, out double guardedBias, out _);
        Assert.True(guardedBias < 0.0, $"Expected shore-guarded port turn when starboard blocked, got {guardedBias:F3}");

        // 2. COLREGs Rule 15: Crossing vessel approaching from starboard -> give way starboard & slow down.
        var own = new MaritimeVesselSim(3, freighterSpec, 0.0, 0.0, headingRad: 0.0);
        var crosser = new MaritimeVesselSim(4, freighterSpec, 420.0, 420.0, headingRad: -DeterministicMath.HalfPi);
        for (int i = 0; i < 500; i++)
        {
            own.Step(in stepFwd, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            crosser.Step(in stepFwd, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
        }
        var crossList = new List<MaritimeVesselSim> { own, crosser };
        MaritimeCollisionAvoidance.ComputeAvoidance(own, crossList, portClear: true, starboardClear: true, out double crossBias, out double crossThrottle);
        Assert.True(crossBias > 0.25, $"Expected Rule 15 starboard give-way, got {crossBias:F3}");
        Assert.True(crossThrottle <= 1.0);

        // 3. Burning / dead-in-water ship ahead triggers wider stand-off avoidance than nominal ship.
        var leader = new MaritimeVesselSim(5, freighterSpec, 0.0, 560.0, headingRad: 0.0);
        var trailer = new MaritimeVesselSim(6, freighterSpec, 0.0, 0.0, headingRad: 0.0);
        trailer.Step(in stepFwd, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
        var pair = new List<MaritimeVesselSim> { trailer, leader };
        MaritimeCollisionAvoidance.ComputeAvoidance(trailer, pair, portClear: true, starboardClear: true, out double nomBias, out double nomThr);

        leader.ApplyProjectileHit(new MaritimeProjectileHit(
            VesselHitZone.Midships, VesselWeaponKind.Rocket, 50.0, 80.0, 25.0, 10.0,
            IsIncendiary: true, TargetModule: VesselVitalModule.FuelBunker));
        MaritimeCollisionAvoidance.ComputeAvoidance(trailer, pair, portClear: true, starboardClear: true, out double hazBias, out double hazThr);
        Assert.True(DeterministicMath.Abs(hazBias) >= DeterministicMath.Abs(nomBias));
        Assert.True(hazThr <= nomThr);

        // 4. Zero heap allocations.
        double sink = 0.0;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                MaritimeCollisionAvoidance.ComputeAvoidance(a, headOnList, portClear: true, starboardClear: true, out double rb, out double ts);
                sink += rb + ts;
            }
        });
        Assert.Equal(0L, alloc);
        Assert.True(double.IsFinite(sink));
    }
}
