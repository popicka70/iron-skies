using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class FighterCockpitMotionModelTests
{
    [Fact]
    public void Bf109FlapHandwheelRotatesMultiTurnConcentricAndNonBf109DefaultsUnchanged()
    {
        foreach (string id in new[] { "bf109-f2", "bf109-g6", "bf109-k4" })
        {
            Assert.Equal(
                FighterCockpitMotionModel.FlapControlStyle.ConcentricHandwheel,
                FighterCockpitMotionModel.ResolveFlapControlStyle(id));
            Assert.Equal(0.0f, FighterCockpitMotionModel.ComputeFlapLeverDeg(id, 0.0), precision: 4);
            Assert.Equal(-360.0f, FighterCockpitMotionModel.ComputeFlapLeverDeg(id, 0.5), precision: 4);
            Assert.Equal(-720.0f, FighterCockpitMotionModel.ComputeFlapLeverDeg(id, 1.0), precision: 4);
        }

        // Unmodified RAF/USAAF toggle levers preserve exact Spitfire 0..+115 deg sweep.
        Assert.Equal(0.0f, FighterCockpitMotionModel.ComputeFlapLeverDeg("typhoon-1b", 0.0), precision: 4);
        Assert.Equal(115.0f, FighterCockpitMotionModel.ComputeFlapLeverDeg("typhoon-1b", 1.0), precision: 4);
    }

    [Fact]
    public void Me262AndHo229ForwardSidewallGearAndFlapLeversTipUpWhenUpAndDownWhenDown()
    {
        // Forward-pointing (-Z) sidewall arm v = (0, +0.018, -0.040):
        // under +X rotation by theta, y' = y*cos(theta) - z*sin(theta) = 0.018*cos(theta) + 0.040*sin(theta).
        // Therefore theta > 0 tips the lever UP and theta < 0 tips the lever DOWN.
        static float TipY(float thetaDeg)
        {
            float rad = thetaDeg * (MathF.PI / 180.0f);
            return 0.018f * MathF.Cos(rad) + 0.040f * MathF.Sin(rad);
        }

        foreach (string id in new[] { "me262-a1a", "ho229-v3" })
        {
            Assert.Equal(
                FighterCockpitMotionModel.GearControlStyle.ForwardSidewallLever,
                FighterCockpitMotionModel.ResolveGearControlStyle(id));
            Assert.Equal(
                FighterCockpitMotionModel.FlapControlStyle.ForwardSidewallLever,
                FighterCockpitMotionModel.ResolveFlapControlStyle(id));

            float gearUpDeg = FighterCockpitMotionModel.ComputeGearLeverDeg(id, 0.0);
            float gearDownDeg = FighterCockpitMotionModel.ComputeGearLeverDeg(id, 1.0);
            Assert.True(gearUpDeg > 0.0f && gearDownDeg < 0.0f, $"{id} GearLever must not be inverted");
            Assert.True(TipY(gearUpDeg) > TipY(gearDownDeg), $"{id} GearLever tip must be higher when UP than DOWN");

            float flapUpDeg = FighterCockpitMotionModel.ComputeFlapLeverDeg(id, 0.0);
            float flapDownDeg = FighterCockpitMotionModel.ComputeFlapLeverDeg(id, 1.0);
            Assert.InRange(flapUpDeg, 10.0f, 30.0f);
            Assert.InRange(flapDownDeg, -45.0f, -20.0f);
            Assert.True(TipY(flapUpDeg) > TipY(flapDownDeg), $"{id} FlapLever tip must be higher when UP than DOWN");
        }
    }

    [Fact]
    public void Bf110AndMe163ConsoleFlapLeversStayAboveConsoleAcrossFullThrow()
    {
        // Bf 110 G-4 FlapLever stands upward-aft (y=+0.065, z=+0.039); y' = 0.065*cos - 0.039*sin.
        float bf110Up = FighterCockpitMotionModel.ComputeFlapLeverDeg("bf110-g4", 0.0);
        float bf110Down = FighterCockpitMotionModel.ComputeFlapLeverDeg("bf110-g4", 1.0);
        Assert.Equal(-25.0f, bf110Up, precision: 4);
        Assert.Equal(20.0f, bf110Down, precision: 4);
        foreach (float deg in new[] { bf110Up, 0.5f * (bf110Up + bf110Down), bf110Down })
        {
            float rad = deg * (MathF.PI / 180.0f);
            float tipY = 0.065f * MathF.Cos(rad) - 0.039f * MathF.Sin(rad);
            Assert.True(tipY > 0.040f, $"Bf 110 FlapLever clipped console at {deg} deg (tipY={tipY})");
        }

        // Me 163 B-1a FlapLever stands upward-forward (y=+0.067, z=-0.044); y' = 0.067*cos + 0.044*sin.
        float kometUp = FighterCockpitMotionModel.ComputeFlapLeverDeg("me163-b1a", 0.0);
        float kometDown = FighterCockpitMotionModel.ComputeFlapLeverDeg("me163-b1a", 1.0);
        Assert.Equal(0.0f, kometUp, precision: 4);
        Assert.Equal(50.0f, kometDown, precision: 4);
        foreach (float deg in new[] { kometUp, 0.5f * (kometUp + kometDown), kometDown })
        {
            float rad = deg * (MathF.PI / 180.0f);
            float tipY = 0.067f * MathF.Cos(rad) + 0.044f * MathF.Sin(rad);
            Assert.True(tipY > 0.060f, $"Me 163 FlapLever clipped console at {deg} deg (tipY={tipY})");
        }
    }

    [Fact]
    public void GyroGunsightMatchesEz42OnFw190D9AndReviOnFixedSightGermanFighters()
    {
        Assert.True(FighterCockpitMotionModel.HasGyroGunsight("fw190-d9"));
        Assert.True(FighterCockpitMotionModel.HasGyroGunsight("p51d-25"));
        Assert.True(FighterCockpitMotionModel.HasGyroGunsight("p47b"));
        Assert.True(FighterCockpitMotionModel.HasGyroGunsight("p47d-25"));

        foreach (string reviId in new[]
                 {
                     "bf109-f2", "bf109-g6", "bf109-k4", "fw190-a8",
                     "bf110-g4", "me262-a1a", "me163-b1a", "ho229-v3",
                 })
        {
            Assert.False(FighterCockpitMotionModel.HasGyroGunsight(reviId), $"{reviId} uses Revi fixed sight");
        }
    }

    [Fact]
    public void Fw190FlapLampsCoverTakeoffApproachBandAndSanitizeNonFiniteInputs()
    {
        var up = FighterCockpitMotionModel.ComputeFw190FlapLamps(0.0);
        Assert.True(up.RetractedLit && !up.TakeoffLit && !up.LandingLit);

        foreach (double takeoffFrac in new[] { 0.20, 0.25, 0.50 })
        {
            var st = FighterCockpitMotionModel.ComputeFw190FlapLamps(takeoffFrac);
            Assert.True(!st.RetractedLit && st.TakeoffLit && !st.LandingLit,
                $"START lamp must illuminate at flap={takeoffFrac}");
        }

        var land = FighterCockpitMotionModel.ComputeFw190FlapLamps(1.0);
        Assert.True(!land.RetractedLit && !land.TakeoffLit && land.LandingLit);

        var nanState = FighterCockpitMotionModel.ComputeFw190FlapLamps(double.NaN);
        Assert.True(nanState.RetractedLit && !nanState.TakeoffLit && !nanState.LandingLit);
    }

    [Fact]
    public void Bf109PressureGaugesRespondPhysicallyToRpmOilTempFuelAndMw50Boost()
    {
        var off = FighterCockpitMotionModel.ComputeBf109Pressures(0.0, 600.0, 2800.0, 20.0, 29.92, 300.0);
        Assert.Equal(0.0f, off.OilPressureKgCm2);
        Assert.Equal(0.0f, off.FuelPressureKgCm2);
        Assert.Equal(0.0f, off.Mw50PressureKgCm2);

        var idle = FighterCockpitMotionModel.ComputeBf109Pressures(600.0, 600.0, 2800.0, 65.0, 18.0, 300.0);
        Assert.InRange(idle.OilPressureKgCm2, 3.0f, 3.5f);
        Assert.InRange(idle.FuelPressureKgCm2, 1.2f, 1.4f);
        Assert.Equal(0.0f, idle.Mw50PressureKgCm2);

        // Combat WEP on K-4 (~1.98 ata = 57.3 inHg): higher oil/fuel pressure + active MW-50 feed.
        var wep = FighterCockpitMotionModel.ComputeBf109Pressures(2800.0, 600.0, 2800.0, 85.0, 57.3, 250.0);
        Assert.True(wep.OilPressureKgCm2 > idle.OilPressureKgCm2);
        Assert.True(wep.FuelPressureKgCm2 > idle.FuelPressureKgCm2);
        Assert.InRange(wep.Mw50PressureKgCm2, 0.80f, 1.05f);

        // Cold oil increases viscosity pressure; empty fuel drops fuel and MW-50 pressure to zero.
        var coldOil = FighterCockpitMotionModel.ComputeBf109Pressures(2400.0, 600.0, 2800.0, 25.0, 40.0, 200.0);
        var hotOil = FighterCockpitMotionModel.ComputeBf109Pressures(2400.0, 600.0, 2800.0, 105.0, 40.0, 200.0);
        Assert.True(coldOil.OilPressureKgCm2 > hotOil.OilPressureKgCm2);

        var dry = FighterCockpitMotionModel.ComputeBf109Pressures(2400.0, 600.0, 2800.0, 75.0, 55.0, 0.0);
        Assert.Equal(0.0f, dry.FuelPressureKgCm2);
        Assert.Equal(0.0f, dry.Mw50PressureKgCm2);
        Assert.True(dry.OilPressureKgCm2 > 5.0f);
    }

    [Fact]
    public void SteadyStateEvaluationAllocatesZeroBytes()
    {
        string[] germanIds =
        [
            "bf109-f2", "bf109-g6", "bf109-k4", "fw190-a8", "fw190-d9",
            "bf110-g4", "me262-a1a", "me163-b1a", "ho229-v3",
        ];
        float sink = 0.0f;

        void RunPass()
        {
            for (int i = 0; i < germanIds.Length; i++)
            {
                string id = germanIds[i];
                sink += FighterCockpitMotionModel.ComputeFlapLeverDeg(id, 0.5);
                sink += FighterCockpitMotionModel.ComputeGearLeverDeg(id, 0.5);
                var lamps = FighterCockpitMotionModel.ComputeFw190FlapLamps(0.35);
                var press = FighterCockpitMotionModel.ComputeBf109Pressures(2500.0, 600.0, 2800.0, 80.0, 52.0, 200.0);
                sink += (lamps.TakeoffLit ? 1.0f : 0.0f) + (FighterCockpitMotionModel.HasGyroGunsight(id) ? 1.0f : 0.0f)
                    + press.OilPressureKgCm2 + press.FuelPressureKgCm2 + press.Mw50PressureKgCm2;
            }
        }

        RunPass();
        long allocated = AllocationProbe.MinAllocatedBytes(RunPass);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
