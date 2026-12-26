using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class TracerAndDebrisVisualTests
{
    [Fact]
    public void TracerVisualModel_HonorsIgnitionDelay_Burnout_AndGlimmspurDimCap()
    {
        // Before 25 ms ignition delay -> invisible (dark flight past muzzle).
        TracerVisualSample early = TracerVisualModel.Evaluate(
            TracerColorKind.Red, ageS: 0.010, ignitionDelayS: 0.025, burnDurationS: 1.0, speedMs: 800.0);
        Assert.False(early.Visible);

        // Active mid-burn red tracer scales streak length linearly with speed (tau = 0.024 s -> 19.2 m at 800 m/s).
        TracerVisualSample active = TracerVisualModel.Evaluate(
            TracerColorKind.Red, ageS: 0.25, ignitionDelayS: 0.025, burnDurationS: 1.0, speedMs: 800.0, nightBoost: 2.0f);
        Assert.True(active.Visible);
        Assert.InRange(active.TailLengthMeters, 18.0f, 20.5f);
        Assert.True(active.SmokeOpacity > 0.02f);

        // Past burnout -> dark.
        TracerVisualSample burned = TracerVisualModel.Evaluate(
            TracerColorKind.Red, ageS: 1.15, ignitionDelayS: 0.025, burnDurationS: 1.0, speedMs: 800.0);
        Assert.False(burned.Visible);

        // Glimmspur night-fighter tracer stays dimmer than daylight/standard tracers at night.
        TracerVisualSample glimm = TracerVisualModel.Evaluate(
            TracerColorKind.DimGlimmspur, ageS: 0.25, ignitionDelayS: 0.025, burnDurationS: 2.2, speedMs: 700.0, nightBoost: 2.5f);
        Assert.True(glimm.Visible);
        Assert.True(glimm.HdrMultiplier < active.HdrMultiplier * 0.35f);
        Assert.True(glimm.Intensity < active.Intensity);
        Assert.True(TracerVisualModel.ComputeNightMuzzleFlashEnergy(sunElevationDeg: -4.0f) > 1.0f);
        Assert.Equal(0.0f, TracerVisualModel.ComputeNightMuzzleFlashEnergy(sunElevationDeg: 25.0f));
    }

    [Fact]
    public void AirframeDebrisModel_DiffsDetachedMask_CapsPoolAt96_AndExpiresAtGround()
    {
        var debris = new AirframeDebrisModel();
        uint prev = 0u;
        uint wingCascade = AirframePartHierarchy.DescendantMaskOf(AirframePartId.WingInnerL);

        debris.SpawnForDetachedMask(
            prev, wingCascade,
            new Vec3(100.0, 200.0, 300.0),
            Quat.FromHeading(0.0),
            new Vec3(0.0, 120.0, 0.0));
        int spawned = debris.ActiveCount;
        Assert.True(spawned >= 4); // WingInnerL, WingOuterL, AileronL, FlapL, GearMainL

        for (int s = 0; s < 60; s++)
        {
            debris.Step(1.0 / 60.0);
        }
        Assert.Equal(spawned, debris.ActiveCount);

        // Dropping past ground height (Z <= groundZ) clears debris cleanly.
        debris.Step(0.016, _ => 5000.0);
        Assert.Equal(0, debris.ActiveCount);

        // Flood pool beyond MaxPieces (96) and confirm hard ring cap holds.
        for (int round = 0; round < 30; round++)
        {
            debris.SpawnForDetachedMask(0u, 0xFFFFu, Vec3.Zero, Quat.Identity, Vec3.Zero, (uint)round);
        }
        Assert.True(debris.ActiveCount <= AirframeDebrisModel.MaxPieces);
    }

    [Fact]
    public void AirframeDebris_FallsAllTheWayToTheGround()
    {
        var debris = new AirframeDebrisModel();
        debris.SpawnForDetachedMask(
            0u, AirframePartHierarchy.DescendantMaskOf(AirframePartId.FuselageRear),
            new Vec3(0.0, 0.0, 3000.0), Quat.FromHeading(0.0), new Vec3(0.0, 120.0, 0.0));
        int spawned = debris.ActiveCount;
        double lowest = 3000.0;
        double seconds = 0.0;
        for (; debris.ActiveCount > 0 && seconds < 200.0; seconds += 1.0 / 60.0)
        {
            foreach (AirframeDebrisModel.Piece piece in debris.Pieces)
            {
                if (piece.Active)
                {
                    lowest = System.Math.Min(lowest, piece.Position.Z);
                }
            }
            if (lowest > 100.0)
            {
                Assert.Equal(spawned, debris.ActiveCount); // nothing may vanish in mid-air
            }
            debris.Step(1.0 / 60.0, _ => 50.0);
        }

        Assert.Equal(0, debris.ActiveCount);
        Assert.InRange(lowest, 50.0, 52.0);
        Assert.InRange(seconds, 30.0, AirframeDebrisModel.MaxLifetimeS);
    }

    [Fact]
    public void BallisticImpactFxModel_RoutesZerlegerAirburst_ToAirburstPuff()
    {
        BallisticImpactVisualKind kind = BallisticImpactFxModel.ClassifyImpact(
            ProjectileImpactKind.Airburst, isWaterSurface: false, caliberMm: 20.0, explosive: true);
        Assert.Equal(BallisticImpactVisualKind.AirburstPuff, kind);
    }
}
