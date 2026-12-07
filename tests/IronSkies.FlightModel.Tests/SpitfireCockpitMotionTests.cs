using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public class SpitfireCockpitMotionTests
{
    [Fact]
    public void StickAngles_NeutralIsZero()
    {
        var angles = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.0, 0.0);
        Assert.Equal(0.0f, angles.ColumnPitchDeg);
        Assert.Equal(0.0f, angles.SpadeRollDeg);
    }

    [Fact]
    public void StickAngles_PitchAndRollRespectSignAndTravelLimits()
    {
        // Pull back (+1 elevator) -> column tilts aft (+X rotation in Godot)
        var pullBack = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(1.0, 0.0);
        Assert.Equal(SpitfireCockpitMotionModel.StickPitchMaxDeg, pullBack.ColumnPitchDeg, precision: 4);
        Assert.Equal(0.0f, pullBack.SpadeRollDeg, precision: 4);

        // Push forward (-1 elevator) -> column tilts forward (-X rotation in Godot)
        var pushFwd = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(-1.0, 0.0);
        Assert.Equal(-SpitfireCockpitMotionModel.StickPitchMaxDeg, pushFwd.ColumnPitchDeg, precision: 4);

        // Roll right (+1 aileron) -> spade grip pivots right (-Z rotation in Godot)
        var rollRight = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.0, 1.0);
        Assert.Equal(0.0f, rollRight.ColumnPitchDeg, precision: 4);
        Assert.Equal(-SpitfireCockpitMotionModel.SpadeGripRollMaxDeg, rollRight.SpadeRollDeg, precision: 4);

        // Roll left (-1 aileron) -> spade grip pivots left (+Z rotation in Godot)
        var rollLeft = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.0, -1.0);
        Assert.Equal(SpitfireCockpitMotionModel.SpadeGripRollMaxDeg, rollLeft.SpadeRollDeg, precision: 4);
    }

    [Fact]
    public void StickAngles_ClampsOutOfRangeAndNonFiniteInputs()
    {
        var clamped = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(2.5, -3.0);
        Assert.Equal(SpitfireCockpitMotionModel.StickPitchMaxDeg, clamped.ColumnPitchDeg, precision: 4);
        Assert.Equal(SpitfireCockpitMotionModel.SpadeGripRollMaxDeg, clamped.SpadeRollDeg, precision: 4);

        var nan = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(double.NaN, double.PositiveInfinity);
        Assert.Equal(0.0f, nan.ColumnPitchDeg);
        Assert.Equal(0.0f, nan.SpadeRollDeg);
    }

    [Fact]
    public void StickAngles_DoesNotAllocate()
    {
        for (int i = 0; i < 1_000; i++)
        {
            _ = SpitfireCockpitMotionModel.ComputeStickAnglesDeg(0.4, -0.6);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        float sink = 0.0f;
        for (int i = 0; i < 10_000; i++)
        {
            var a = SpitfireCockpitMotionModel.ComputeStickAnglesDeg((i % 21 - 10) * 0.1, (i % 19 - 9) * 0.1);
            sink += a.ColumnPitchDeg + a.SpadeRollDeg;
        }

        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.True(float.IsFinite(sink));
        Assert.Equal(0, allocated);
    }
}
