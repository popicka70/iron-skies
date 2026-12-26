using IronSkies.FlightModel.Input;

namespace IronSkies.FlightModel.Tests;

public sealed class JoystickButtonBindingModelTests
{
    [Theory]
    [InlineData(JoystickButtonBindingModel.DpadUpButtonIndex, true, "HAT Up")]
    [InlineData(JoystickButtonBindingModel.DpadUpButtonIndex, false, "HAT Up")]
    [InlineData(JoystickButtonBindingModel.DpadDownButtonIndex, true, "HAT Down")]
    [InlineData(JoystickButtonBindingModel.DpadDownButtonIndex, false, "HAT Down")]
    [InlineData(JoystickButtonBindingModel.DpadLeftButtonIndex, true, "HAT Left")]
    [InlineData(JoystickButtonBindingModel.DpadLeftButtonIndex, false, "HAT Left")]
    [InlineData(JoystickButtonBindingModel.DpadRightButtonIndex, true, "HAT Right")]
    [InlineData(JoystickButtonBindingModel.DpadRightButtonIndex, false, "HAT Right")]
    [InlineData(0, true, "Btn 1")]
    [InlineData(0, false, "button 1")]
    [InlineData(15, true, "Btn 16")]
    [InlineData(15, false, "button 16")]
    [InlineData(27, true, "Btn 28")]
    [InlineData(27, false, "button 28")]
    [InlineData(-1, true, "")]
    [InlineData(-1, false, "")]
    public void FormatButtonTokenHandlesDpadAndGenericButtons(
        int buttonIndex, bool compact, string expected)
    {
        Assert.Equal(expected, JoystickButtonBindingModel.FormatButtonToken(buttonIndex, compact));
    }

    [Fact]
    public void FormatCompactLabelOmitsLongVendorNameForSingleDeviceAndMarksMultiDeviceOrOffline()
    {
        const string longVkbName =
            "www.vkb-sim.pro www.forum.vkb-sim.pro © Alex Oz 2012-2015 VKB Fat Mamba(Pro) #011";

        Assert.Equal(
            "Not bound",
            JoystickButtonBindingModel.FormatCompactLabel(longVkbName, 0, -1, connected: true, multiDevice: false));

        Assert.Equal(
            "Btn 1",
            JoystickButtonBindingModel.FormatCompactLabel(longVkbName, 0, 0, connected: true, multiDevice: false));

        Assert.Equal(
            "HAT Up",
            JoystickButtonBindingModel.FormatCompactLabel(
                longVkbName, 0, JoystickButtonBindingModel.DpadUpButtonIndex, connected: true, multiDevice: false));

        Assert.Equal(
            "J2 · Btn 28",
            JoystickButtonBindingModel.FormatCompactLabel(longVkbName, 1, 27, connected: true, multiDevice: true));

        Assert.Equal(
            "J1 · Btn 16 (off)",
            JoystickButtonBindingModel.FormatCompactLabel(longVkbName, 0, 15, connected: false, multiDevice: true));

        Assert.Equal(
            "Btn 16 (off)",
            JoystickButtonBindingModel.FormatCompactLabel(longVkbName, 0, 15, connected: false, multiDevice: false));
    }

    [Fact]
    public void FormatFullLabelPreservesDeviceNameAndDisconnectedStatus()
    {
        Assert.Equal(
            "Not bound",
            JoystickButtonBindingModel.FormatFullLabel("VKB", 0, -1, connected: true));

        Assert.Equal(
            "VKB · button 1",
            JoystickButtonBindingModel.FormatFullLabel("VKB", 0, 0, connected: true));

        Assert.Equal(
            "VKB · HAT Left (disconnected)",
            JoystickButtonBindingModel.FormatFullLabel(
                "VKB", 0, JoystickButtonBindingModel.DpadLeftButtonIndex, connected: false));

        Assert.Equal(
            "Device 2 · button 28",
            JoystickButtonBindingModel.FormatFullLabel("", 2, 27, connected: true));
    }

    [Fact]
    public void FormatAxisHalfLabelsHandleRockerAxesCompactAndFull()
    {
        Assert.Equal("Axis 5+", JoystickButtonBindingModel.FormatAxisHalfToken(4, +1, compact: true));
        Assert.Equal("Axis 5-", JoystickButtonBindingModel.FormatAxisHalfToken(4, -1, compact: true));
        Assert.Equal("axis 5 (+)", JoystickButtonBindingModel.FormatAxisHalfToken(4, +1, compact: false));
        Assert.Equal("axis 5 (-)", JoystickButtonBindingModel.FormatAxisHalfToken(4, -1, compact: false));
        Assert.Equal("", JoystickButtonBindingModel.FormatAxisHalfToken(-1, +1, compact: true));
        Assert.Equal("", JoystickButtonBindingModel.FormatAxisHalfToken(4, 0, compact: true));

        Assert.Equal(
            "Axis 5+",
            JoystickButtonBindingModel.FormatCompactLabel(
                "T.Flight Hotas X", 0, -1, axisIndex: 4, axisDirection: +1, connected: true, multiDevice: false));
        Assert.Equal(
            "J2 · Axis 5- (off)",
            JoystickButtonBindingModel.FormatCompactLabel(
                "T.Flight Hotas X", 1, -1, axisIndex: 4, axisDirection: -1, connected: false, multiDevice: true));
        Assert.Equal(
            "T.Flight Hotas X · axis 5 (+)",
            JoystickButtonBindingModel.FormatFullLabel(
                "T.Flight Hotas X", 0, -1, axisIndex: 4, axisDirection: +1, connected: true));
    }

    [Fact]
    public void IsSameDevicePrefersGuidThenNameThenIndex()
    {
        Assert.True(JoystickButtonBindingModel.IsSameDevice(
            "guid-1", "Stick A", 0,
            "guid-1", "Stick A", 1));

        Assert.False(JoystickButtonBindingModel.IsSameDevice(
            "guid-1", "Stick A", 0,
            "guid-2", "Stick A", 0));

        Assert.True(JoystickButtonBindingModel.IsSameDevice(
            "", "VKB Fat Mamba", 0,
            "guid-1", "VKB Fat Mamba", 2));

        Assert.False(JoystickButtonBindingModel.IsSameDevice(
            "", "VKB Fat Mamba", 0,
            "guid-1", "TWCS Throttle", 0));

        Assert.True(JoystickButtonBindingModel.IsSameDevice(
            "", "", 1,
            "", "", 1));

        Assert.False(JoystickButtonBindingModel.IsSameDevice(
            "", "", -1,
            "", "", -1));
    }
}
