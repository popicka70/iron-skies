using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

public sealed class BombsightUiModelTests
{
    [Fact]
    public void StepperControl_ResolvesLeftRightClickRightResetAndWheel()
    {
        var table = new BombsightUiHitTable();
        table.Clear(fullScreenMask: true);
        int idx = table.AddStepper(
            x: 100f,
            y: 200f,
            width: 150f,
            height: 46f,
            BombsightUiCommand.TargetAltDecrease,
            BombsightUiCommand.TargetAltIncrease,
            BombsightUiCommand.TargetAltReset);

        Assert.Equal(idx, table.HitTestControl(120f, 220f));
        Assert.Equal(BombsightUiCommand.TargetAltDecrease, table.ResolveLeftClick(idx, 120f));
        Assert.Equal(BombsightUiCommand.TargetAltIncrease, table.ResolveLeftClick(idx, 220f));
        Assert.Equal(BombsightUiCommand.TargetAltReset, table.ResolveRightClick(idx));
        Assert.Equal(BombsightUiCommand.TargetAltIncrease, table.ResolveWheel(idx, wheelUp: true));
        Assert.Equal(BombsightUiCommand.TargetAltDecrease, table.ResolveWheel(idx, wheelUp: false));
    }

    [Fact]
    public void ButtonControl_ResolvesPrimaryClickAndIgnoresResetAndWheel()
    {
        var table = new BombsightUiHitTable();
        table.Clear(fullScreenMask: false);
        int idx = table.AddButton(400f, 500f, 90f, 32f, BombsightUiCommand.ReleaseBomb);

        Assert.Equal(idx, table.HitTestControl(445f, 516f));
        Assert.Equal(-1, table.HitTestControl(10f, 10f));
        Assert.True(table.CapturesPoint(445f, 516f));
        Assert.False(table.CapturesPoint(10f, 10f));

        Assert.Equal(BombsightUiCommand.ReleaseBomb, table.ResolveLeftClick(idx, 410f));
        Assert.Equal(BombsightUiCommand.ReleaseBomb, table.ResolveLeftClick(idx, 480f));
        Assert.Equal(BombsightUiCommand.None, table.ResolveRightClick(idx));
        Assert.Equal(BombsightUiCommand.None, table.ResolveWheel(idx, wheelUp: true));
    }

    [Fact]
    public void ApertureRegion_CircularAndRectangularHitTestsWork()
    {
        var table = new BombsightUiHitTable();
        table.Clear(fullScreenMask: true);
        table.SetAperture(new BombsightApertureRegion(
            Enabled: true,
            IsCircular: true,
            CenterX: 640f,
            CenterY: 360f,
            HalfWidth: 200f,
            HalfHeight: 200f));

        Assert.True(table.Aperture.Contains(640f, 360f));
        Assert.True(table.Aperture.Contains(740f, 460f));
        Assert.False(table.Aperture.Contains(830f, 550f));

        table.SetAperture(new BombsightApertureRegion(
            Enabled: true,
            IsCircular: false,
            CenterX: 640f,
            CenterY: 360f,
            HalfWidth: 220f,
            HalfHeight: 160f));

        Assert.True(table.Aperture.Contains(850f, 510f));
        Assert.False(table.Aperture.Contains(870f, 510f));
    }

    [Fact]
    public void HitTableOperations_AllocateZeroBytes()
    {
        var table = new BombsightUiHitTable();

        void Cycle()
        {
            table.Clear(fullScreenMask: true);
            table.SetAperture(new BombsightApertureRegion(true, true, 640f, 360f, 250f, 250f));
            int a = table.AddStepper(20f, 100f, 150f, 46f, BombsightUiCommand.CourseDecrease, BombsightUiCommand.CourseIncrease, BombsightUiCommand.CourseReset);
            int b = table.AddButton(20f, 160f, 150f, 46f, BombsightUiCommand.ToggleAutopilot);
            int hit = table.HitTestControl(130f, 120f);
            _ = table.ResolveLeftClick(hit, 130f);
            _ = table.ResolveWheel(a, true);
            _ = table.ResolveLeftClick(b, 50f);
            _ = table.CapturesPoint(640f, 360f);
        }

        for (int i = 0; i < 500; i++)
        {
            Cycle();
        }

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => { },
            body: () =>
            {
                for (int i = 0; i < 5_000; i++)
                {
                    Cycle();
                }
            });

        Assert.Equal(0L, allocated);
    }
}
