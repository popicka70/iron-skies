using System;
using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Tests;

public sealed class DisplayPacingModelTests
{
    [Fact]
    public void DefaultsUseVsyncOnAndAutoFrameRateCap()
    {
        // Owner decision (spec 0038): VSync on and auto refresh-divisor cap by default.
        Assert.Equal(DisplayVsyncMode.On, DisplayPacingModel.DefaultVsyncMode);
        Assert.Equal(FrameRateCapSetting.Auto, DisplayPacingModel.DefaultFrameRateCap);
        Assert.Equal(0, DisplayPacingModel.ResolveCapFps(DisplayPacingModel.DefaultFrameRateCap, 160.0));
        Assert.Equal(DisplayPacingModel.DefaultVsyncMode, DisplayPacingModel.ParseVsyncMode(null));
        Assert.Equal(DisplayPacingModel.DefaultFrameRateCap, DisplayPacingModel.ParseFrameRateCap(null));
    }

    [Fact]
    public void VsyncModesRoundTripInMenuOrder()
    {
        Assert.Equal(
            Enum.GetValues<DisplayVsyncMode>().Length, DisplayPacingModel.VsyncModes.Length);

        int index = 0;
        foreach (DisplayVsyncMode mode in DisplayPacingModel.VsyncModes)
        {
            // The menus select by enum value, so menu order must equal the enum order.
            Assert.Equal(index++, (int)mode);
            string raw = DisplayPacingModel.ToConfigString(mode);
            Assert.Equal(mode, DisplayPacingModel.ParseVsyncMode(raw));
            Assert.Equal(mode, DisplayPacingModel.ParseVsyncMode($"  {raw.ToUpperInvariant()} "));
            Assert.False(string.IsNullOrWhiteSpace(DisplayPacingModel.DisplayName(mode)));
        }

        Assert.Equal(
            new[] { "on", "adaptive", "mailbox", "off" },
            new[]
            {
                DisplayPacingModel.ToConfigString(DisplayVsyncMode.On),
                DisplayPacingModel.ToConfigString(DisplayVsyncMode.Adaptive),
                DisplayPacingModel.ToConfigString(DisplayVsyncMode.Mailbox),
                DisplayPacingModel.ToConfigString(DisplayVsyncMode.Off),
            });
    }

    [Fact]
    public void FrameRateCapsRoundTripInMenuOrder()
    {
        Assert.Equal(
            Enum.GetValues<FrameRateCapSetting>().Length, DisplayPacingModel.FrameRateCaps.Length);

        int index = 0;
        foreach (FrameRateCapSetting cap in DisplayPacingModel.FrameRateCaps)
        {
            Assert.Equal(index++, (int)cap);
            string raw = DisplayPacingModel.ToConfigString(cap);
            Assert.Equal(cap, DisplayPacingModel.ParseFrameRateCap(raw));
            Assert.Equal(cap, DisplayPacingModel.ParseFrameRateCap($"  {raw.ToUpperInvariant()} "));
            Assert.False(string.IsNullOrWhiteSpace(DisplayPacingModel.DisplayName(cap)));
        }

        Assert.Equal("half_refresh", DisplayPacingModel.ToConfigString(FrameRateCapSetting.HalfRefresh));
        Assert.Equal("third_refresh", DisplayPacingModel.ToConfigString(FrameRateCapSetting.ThirdRefresh));
        Assert.Equal("60", DisplayPacingModel.ToConfigString(FrameRateCapSetting.Fps60));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("   ")]
    [InlineData("triple-buffered")]
    [InlineData("1")]
    public void UnknownVsyncStringsFallBackToTheDefault(string? raw)
    {
        Assert.Equal(DisplayVsyncMode.On, DisplayPacingModel.ParseVsyncMode(raw));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("")]
    [InlineData("   ")]
    [InlineData("75")]
    [InlineData("quarter_refresh")]
    [InlineData("-1")]
    public void UnknownCapStringsFallBackToTheDefault(string? raw)
    {
        Assert.Equal(FrameRateCapSetting.Auto, DisplayPacingModel.ParseFrameRateCap(raw));
    }

    [Theory]
    [InlineData(FrameRateCapSetting.Off, 160.0, 0)]
    [InlineData(FrameRateCapSetting.Auto, 160.0, 0)] // starts uncapped; FrameClockGovernor sets the cap
    [InlineData(FrameRateCapSetting.Refresh, 160.0, 160)]
    [InlineData(FrameRateCapSetting.HalfRefresh, 160.0, 80)]
    [InlineData(FrameRateCapSetting.ThirdRefresh, 160.0, 53)]
    [InlineData(FrameRateCapSetting.Refresh, 159.98, 160)]
    [InlineData(FrameRateCapSetting.HalfRefresh, 159.98, 80)]
    [InlineData(FrameRateCapSetting.ThirdRefresh, 159.98, 53)]
    [InlineData(FrameRateCapSetting.HalfRefresh, 143.85, 72)]
    [InlineData(FrameRateCapSetting.ThirdRefresh, 144.0, 48)]
    [InlineData(FrameRateCapSetting.HalfRefresh, 59.94, 30)]
    [InlineData(FrameRateCapSetting.HalfRefresh, 165.0, 83)]
    [InlineData(FrameRateCapSetting.Fps60, 160.0, 60)]
    [InlineData(FrameRateCapSetting.Fps90, 160.0, 90)]
    [InlineData(FrameRateCapSetting.Fps120, 160.0, 120)]
    public void CapResolvesAgainstTheRefreshRate(FrameRateCapSetting cap, double refreshHz, int expected)
    {
        Assert.Equal(expected, DisplayPacingModel.ResolveCapFps(cap, refreshHz));
    }

    [Theory]
    [InlineData(0.0)]
    [InlineData(-1.0)]
    [InlineData(1.0)]
    [InlineData(23.9)]
    [InlineData(1000.5)]
    [InlineData(double.NaN)]
    [InlineData(double.PositiveInfinity)]
    [InlineData(double.NegativeInfinity)]
    public void UnknownRefreshLeavesRefreshRelativeCapsUncappedAndFixedCapsAlone(double refreshHz)
    {
        Assert.False(DisplayPacingModel.IsPlausibleRefresh(refreshHz));
        Assert.Equal(0, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.Off, refreshHz));
        Assert.Equal(0, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.Refresh, refreshHz));
        Assert.Equal(0, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.HalfRefresh, refreshHz));
        Assert.Equal(0, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.ThirdRefresh, refreshHz));
        Assert.Equal(60, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.Fps60, refreshHz));
        Assert.Equal(90, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.Fps90, refreshHz));
        Assert.Equal(120, DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.Fps120, refreshHz));
    }

    [Fact]
    public void RefreshRelativeCapsNeverExceedTheRefreshRate()
    {
        foreach (double hz in new[] { 24.0, 30.0, 50.0, 59.94, 60.0, 75.0, 100.0, 119.88, 120.0, 143.85, 144.0, 165.0, 240.0, 360.0 })
        {
            int full = DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.Refresh, hz);
            int half = DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.HalfRefresh, hz);
            int third = DisplayPacingModel.ResolveCapFps(FrameRateCapSetting.ThirdRefresh, hz);
            Assert.InRange(full, 1, (int)System.Math.Ceiling(hz));
            Assert.True(half < full, $"half {half} < full {full} at {hz} Hz");
            Assert.True(third < half, $"third {third} < half {half} at {hz} Hz");
        }
    }

    [Theory]
    [InlineData(new string[0], false)]
    [InlineData(new[] { "--air-start", "--quality", "medium" }, false)]
    [InlineData(new[] { "--pacing-trace", "out.csv" }, true)]
    [InlineData(new[] { "--pacing-trace", "out.csv", "--pacing-interactive" }, false)]
    [InlineData(new[] { "--pacing-interactive", "--pacing-trace", "out.csv" }, false)]
    [InlineData(new[] { "--pacing-trace", "out.csv", "--pacing-interactive", "--benchmark" }, true)]
    [InlineData(new[] { "--globe-profile" }, true)]
    [InlineData(new[] { "--traversal-test" }, true)]
    public void IsDiagnosticRunRespectsInteractivePacing(string[] args, bool expected)
    {
        Assert.Equal(expected, DisplayPacingModel.IsDiagnosticRun(args));
    }
}
