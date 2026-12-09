using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests.Control;

public sealed class CockpitLookModelTests
{
    [Fact]
    public void Defaults_AreCenteredYawAndCockpitPitch()
    {
        var look = new CockpitLookModel();

        Assert.Equal(0.0, look.YawRadians, 12);
        Assert.Equal(0.0, look.YawDegrees, 12);
        Assert.Equal(CockpitLookModel.DefaultCockpitPitchRadians, look.PitchRadians, 12);
        Assert.Equal(145.0, CockpitLookModel.MaxYawDegrees, 12);
        Assert.Equal(145.0 * DeterministicMath.Pi / 180.0, CockpitLookModel.MaxYawRadians, 12);
        Assert.Equal(-0.9, CockpitLookModel.MinPitchRadians, 12);
        Assert.Equal(1.25, CockpitLookModel.MaxPitchRadians, 12);
    }

    [Theory]
    [InlineData(0.0, 0.0)]
    [InlineData(2.53, 2.53)]
    [InlineData(-2.53, -2.53)]
    [InlineData(3.14, CockpitLookModel.MaxYawRadians)]
    [InlineData(-3.14, -CockpitLookModel.MaxYawRadians)]
    [InlineData(double.NaN, 0.0)]
    [InlineData(double.PositiveInfinity, 0.0)]
    [InlineData(double.NegativeInfinity, 0.0)]
    public void ClampYaw_EnforcesPlusMinus145DegreesAndFiniteSafety(double input, double expected)
    {
        Assert.Equal(expected, CockpitLookModel.ClampYaw(input), 12);
    }

    [Theory]
    [InlineData(0.0, 0.0)]
    [InlineData(-0.10, -0.10)]
    [InlineData(1.25, 1.25)]
    [InlineData(-0.90, -0.90)]
    [InlineData(2.0, CockpitLookModel.MaxPitchRadians)]
    [InlineData(-2.0, CockpitLookModel.MinPitchRadians)]
    [InlineData(double.NaN, CockpitLookModel.DefaultCockpitPitchRadians)]
    [InlineData(double.PositiveInfinity, CockpitLookModel.DefaultCockpitPitchRadians)]
    [InlineData(double.NegativeInfinity, CockpitLookModel.DefaultCockpitPitchRadians)]
    public void ClampPitch_EnforcesEnvelopeAndFiniteSafety(double input, double expected)
    {
        Assert.Equal(expected, CockpitLookModel.ClampPitch(input), 12);
    }

    [Fact]
    public void SetImmediate_AndReset_ClampAndRestoreCleanly()
    {
        var look = new CockpitLookModel(10.0, -5.0);
        Assert.Equal(CockpitLookModel.MaxYawRadians, look.YawRadians, 12);
        Assert.Equal(145.0, look.YawDegrees, 9);
        Assert.Equal(CockpitLookModel.MinPitchRadians, look.PitchRadians, 12);

        look.SetImmediate(-4.0, 3.0);
        Assert.Equal(-CockpitLookModel.MaxYawRadians, look.YawRadians, 12);
        Assert.Equal(-145.0, look.YawDegrees, 9);
        Assert.Equal(CockpitLookModel.MaxPitchRadians, look.PitchRadians, 12);
        Assert.Equal(CockpitLookModel.MaxPitchRadians / DeterministicMath.DegToRad, look.PitchDegrees, 9);

        look.Reset();
        Assert.Equal(0.0, look.YawRadians, 12);
        Assert.Equal(CockpitLookModel.DefaultCockpitPitchRadians, look.PitchRadians, 12);

        look.SetImmediate(1.2, 0.5);
        look.Reset(0.0);
        Assert.Equal(0.0, look.YawRadians, 12);
        Assert.Equal(0.0, look.PitchRadians, 12);
    }

    [Fact]
    public void ApplyMouseDelta_FollowsGodotSignConventionAndClampsTo145Degrees()
    {
        var look = new CockpitLookModel(0.0, 0.0);

        // Dragging right (+deltaX) looks right (-YawRadians).
        look.ApplyMouseDelta(deltaXPx: 100.0, deltaYPx: 0.0);
        Assert.Equal(-0.25, look.YawRadians, 12);
        Assert.Equal(0.0, look.PitchRadians, 12);

        // Dragging down (+deltaY) looks down (-PitchRadians).
        look.ApplyMouseDelta(deltaXPx: 0.0, deltaYPx: 100.0);
        Assert.Equal(-0.25, look.YawRadians, 12);
        Assert.Equal(-0.25, look.PitchRadians, 12);

        // Large drag left/up clamps exactly to +145 deg yaw and +1.25 rad pitch.
        look.ApplyMouseDelta(deltaXPx: -5000.0, deltaYPx: -5000.0);
        Assert.Equal(CockpitLookModel.MaxYawRadians, look.YawRadians, 12);
        Assert.Equal(CockpitLookModel.MaxPitchRadians, look.PitchRadians, 12);

        // Large drag right/down clamps exactly to -145 deg yaw and -0.9 rad pitch.
        look.ApplyMouseDelta(deltaXPx: 5000.0, deltaYPx: 5000.0);
        Assert.Equal(-CockpitLookModel.MaxYawRadians, look.YawRadians, 12);
        Assert.Equal(CockpitLookModel.MinPitchRadians, look.PitchRadians, 12);
    }

    [Fact]
    public void ApplyMouseDelta_IgnoresNonFiniteAndInvalidSensitivity()
    {
        var look = new CockpitLookModel(0.5, 0.2);

        look.ApplyMouseDelta(double.NaN, double.PositiveInfinity);
        Assert.Equal(0.5, look.YawRadians, 12);
        Assert.Equal(0.2, look.PitchRadians, 12);

        look.ApplyMouseDelta(10.0, 10.0, sensitivityRadPerPx: double.NaN);
        look.ApplyMouseDelta(10.0, 10.0, sensitivityRadPerPx: 0.0);
        look.ApplyMouseDelta(10.0, 10.0, sensitivityRadPerPx: -0.01);
        Assert.Equal(0.5, look.YawRadians, 12);
        Assert.Equal(0.2, look.PitchRadians, 12);

        // Partial NaN only ignores the non-finite axis.
        look.ApplyMouseDelta(double.NaN, 10.0);
        Assert.Equal(0.5, look.YawRadians, 12);
        Assert.Equal(0.2 - 10.0 * CockpitLookModel.DefaultMouseSensitivityRadPerPx, look.PitchRadians, 12);
    }

    [Fact]
    public void ApplyPanInput_IntegratesDiagonalAndClampsAt145Degrees()
    {
        var look = new CockpitLookModel(0.0, 0.0);

        // +yawAxis = look left (+Yaw), +pitchAxis = look up (+Pitch)
        look.ApplyPanInput(yawAxis: 1.0, pitchAxis: 1.0, deltaSeconds: 0.25);
        Assert.Equal(CockpitLookModel.DefaultPanYawRateRadPerSec * 0.25, look.YawRadians, 12);
        Assert.Equal(CockpitLookModel.DefaultPanPitchRateRadPerSec * 0.25, look.PitchRadians, 12);

        // Oversized inputs > 1.0 are clamped to [-1, 1] before integrating.
        look.SetImmediate(0.0, 0.0);
        look.ApplyPanInput(yawAxis: 4.0, pitchAxis: -3.0, deltaSeconds: 0.1);
        Assert.Equal(CockpitLookModel.DefaultPanYawRateRadPerSec * 0.1, look.YawRadians, 12);
        Assert.Equal(-CockpitLookModel.DefaultPanPitchRateRadPerSec * 0.1, look.PitchRadians, 12);

        // Sustained pan hits exact +/-145 deg and [MinPitch, MaxPitch] bounds.
        for (int i = 0; i < 600; i++)
        {
            look.ApplyPanInput(yawAxis: 1.0, pitchAxis: 1.0, deltaSeconds: 1.0 / 240.0);
        }
        Assert.Equal(CockpitLookModel.MaxYawRadians, look.YawRadians, 12);
        Assert.Equal(CockpitLookModel.MaxPitchRadians, look.PitchRadians, 12);

        for (int i = 0; i < 1200; i++)
        {
            look.ApplyPanInput(yawAxis: -1.0, pitchAxis: -1.0, deltaSeconds: 1.0 / 240.0);
        }
        Assert.Equal(-CockpitLookModel.MaxYawRadians, look.YawRadians, 12);
        Assert.Equal(CockpitLookModel.MinPitchRadians, look.PitchRadians, 12);
    }

    [Fact]
    public void ApplyPanInput_IgnoresNonFiniteAndNonPositiveDeltaOrRates()
    {
        var look = new CockpitLookModel(0.4, -0.2);

        look.ApplyPanInput(1.0, 1.0, 0.0);
        look.ApplyPanInput(1.0, 1.0, -0.1);
        look.ApplyPanInput(1.0, 1.0, double.NaN);
        look.ApplyPanInput(1.0, 1.0, double.PositiveInfinity);
        look.ApplyPanInput(double.NaN, double.NegativeInfinity, 0.1);
        look.ApplyPanInput(1.0, 1.0, 0.1, yawRateRadPerSec: -1.0, pitchRateRadPerSec: double.NaN);

        Assert.Equal(0.4, look.YawRadians, 12);
        Assert.Equal(-0.2, look.PitchRadians, 12);
    }

    [Fact]
    public void Operations_AllocateZeroBytes()
    {
        var look = new CockpitLookModel();
        for (int i = 0; i < 128; i++)
        {
            look.ApplyPanInput(0.5, -0.25, 1.0 / 240.0);
            look.ApplyMouseDelta(1.0, -1.0);
            _ = look.YawDegrees;
            _ = look.PitchDegrees;
            look.SetImmediate(0.1, -0.1);
            look.Reset();
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                look.ApplyPanInput(0.5, -0.25, 1.0 / 240.0);
                look.ApplyMouseDelta(1.0, -1.0);
                _ = look.YawDegrees;
                _ = look.PitchDegrees;
                look.SetImmediate(0.1, -0.1);
                look.Reset();
            }
        });

        Assert.Equal(0, allocated);
    }
}
