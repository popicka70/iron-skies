using System.Text.RegularExpressions;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class HudCompassAndFovTests
{
    [Theory]
    [InlineData(0.0, 0.0)]
    [InlineData(360.0, 0.0)]
    [InlineData(-1.0, 359.0)]
    [InlineData(725.5, 5.5)]
    [InlineData(-365.25, 354.75)]
    [InlineData(-1e-17, 0.0)]
    [InlineData(double.NaN, 0.0)]
    [InlineData(double.PositiveInfinity, 0.0)]
    public void HudCompass_WrapDegrees_NormalizesIntoHalfOpenRange(double input, double expected)
    {
        double actual = HudCompassModel.WrapDegrees(input);
        Assert.InRange(actual, 0.0, 359.999999999);
        Assert.True(actual < 360.0);
        Assert.Equal(expected, actual, 6);
    }

    [Theory]
    [InlineData(0.0, "N", "000°")]
    [InlineData(44.0, "NE", "044°")]
    [InlineData(90.0, "E", "090°")]
    [InlineData(135.0, "SE", "135°")]
    [InlineData(180.0, "S", "180°")]
    [InlineData(225.0, "SW", "225°")]
    [InlineData(270.0, "W", "270°")]
    [InlineData(315.0, "NW", "315°")]
    [InlineData(359.7, "N", "000°")]
    public void HudCompass_ReadoutAndCardinals_FormatDeterministically(
        double headingDeg,
        string expectedCardinal,
        string expectedText)
    {
        var model = new HudCompassModel();
        model.Update(headingDeg);

        Assert.Equal(expectedCardinal, model.CardinalText);
        Assert.Equal(expectedText, model.HeadingText);
        Assert.Equal(expectedText, HudCompassModel.FormatHeadingDegrees(model.DisplayHeadingDegrees));
    }

    [Fact]
    public void HudCompass_TicksAcrossNorthWrap_AreOrderedWithExactDeltasAndLabels()
    {
        var model = new HudCompassModel();
        model.Update(358.0, homeBearingDegrees: 12.0, halfSpanDegrees: 45.0);

        Assert.True(model.VisibleTickCount > 0);
        double prevDelta = -100.0;
        bool saw330 = false;
        bool sawNorth = false;
        bool saw030 = false;

        for (int i = 0; i < model.VisibleTickCount; i++)
        {
            CompassTick tick = model.GetTick(i);
            Assert.InRange(tick.DeltaDegrees, -45.001, 45.001);
            Assert.True(tick.DeltaDegrees > prevDelta);
            prevDelta = tick.DeltaDegrees;

            if (tick.Degree == 330)
            {
                saw330 = true;
                Assert.True(tick.IsMajor);
                Assert.Equal("33", tick.Label);
            }
            else if (tick.Degree == 0)
            {
                sawNorth = true;
                Assert.True(tick.IsMajor);
                Assert.True(tick.IsCardinalOrIntercardinal);
                Assert.Equal("N", tick.Label);
                Assert.Equal(2.0, tick.DeltaDegrees, 6);
            }
            else if (tick.Degree == 30)
            {
                saw030 = true;
                Assert.True(tick.IsMajor);
                Assert.Equal("03", tick.Label);
                Assert.Equal(32.0, tick.DeltaDegrees, 6);
            }
        }

        Assert.True(saw330 && sawNorth && saw030);
        Assert.True(model.HasHomeBearing);
        Assert.Equal(14.0, model.HomeBearingDeltaDegrees, 6);
        Assert.False(model.HomeBearingClampedLeft);
        Assert.False(model.HomeBearingClampedRight);
        Assert.Equal("012°", model.HomeBearingText);
    }

    [Fact]
    public void HudCompass_HomeBearingClampsLeftAndRightOutsideTapeSpan()
    {
        var model = new HudCompassModel();

        model.Update(10.0, homeBearingDegrees: 280.0, halfSpanDegrees: 45.0);
        Assert.True(model.HasHomeBearing);
        Assert.Equal(-90.0, model.HomeBearingDeltaDegrees, 6);
        Assert.True(model.HomeBearingClampedLeft);
        Assert.False(model.HomeBearingClampedRight);

        model.Update(350.0, homeBearingDegrees: 95.0, halfSpanDegrees: 45.0);
        Assert.Equal(105.0, model.HomeBearingDeltaDegrees, 6);
        Assert.False(model.HomeBearingClampedLeft);
        Assert.True(model.HomeBearingClampedRight);

        model.Update(120.0, homeBearingDegrees: null);
        Assert.False(model.HasHomeBearing);
        Assert.Equal(string.Empty, model.HomeBearingText);
    }

    [Fact]
    public void HudCompass_EnuHeadingAndHomeBearing_MatchNavigationConventions()
    {
        double eastHeading = HudCompassModel.HeadingDegreesFromEnuOrientation(
            Quat.FromHeading(DeterministicMath.HalfPi));
        Assert.Equal(90.0, eastHeading, 4);

        double? bearingEast = HudCompassModel.HomeBearingDegreesFromEnu(
            new Vec3(0.0, 0.0, 100.0), homeEast: 1000.0, homeNorth: 0.0);
        Assert.NotNull(bearingEast);
        Assert.Equal(90.0, bearingEast!.Value, 4);

        double? atHome = HudCompassModel.HomeBearingDegreesFromEnu(
            new Vec3(10.0, 20.0, 0.0), homeEast: 10.2, homeNorth: 20.2);
        Assert.Null(atHome);
    }

    [Fact]
    public void HudCompass_Update_AllocatesZeroBytes()
    {
        var model = new HudCompassModel();
        for (int i = 0; i < 64; i++)
        {
            model.Update(i * 5.7, (i * 13.3) % 360.0);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                model.Update((i * 0.37) % 360.0, (i * 1.13) % 360.0);
                _ = model.HeadingText;
                _ = model.HomeBearingText;
                _ = model.VisibleTicks;
            }
        });

        Assert.Equal(0, allocated);
    }

    [Fact]
    public void CockpitFov_PresetsAndSmoothStep_ConvergeWithoutOvershoot()
    {
        var fov = new CockpitFovModel();
        Assert.Equal(CockpitFovModel.NormalFovDegrees, fov.CurrentFovDegrees, 6);
        Assert.Equal(CockpitFovPreset.Normal, fov.ActivePreset);

        // Switch to Zoom (42 deg)
        fov.Update(
            CockpitFovMode.Presets,
            wideJustPressed: false,
            normalJustPressed: false,
            zoomJustPressed: true,
            joystickAxisAvailable: false,
            joystickAxisValue: 0.0,
            deltaSeconds: 1.0 / 60.0);
        Assert.Equal(CockpitFovPreset.Zoom, fov.ActivePreset);
        Assert.Equal(42.0, fov.TargetFovDegrees, 6);
        Assert.InRange(fov.CurrentFovDegrees, 42.0, 72.0);

        for (int i = 0; i < 90; i++)
        {
            fov.Update(
                CockpitFovMode.Presets,
                wideJustPressed: false,
                normalJustPressed: false,
                zoomJustPressed: false,
                joystickAxisAvailable: false,
                joystickAxisValue: 0.0,
                deltaSeconds: 1.0 / 60.0);
            Assert.True(fov.CurrentFovDegrees >= 42.0 - 1e-6);
        }

        Assert.Equal(42.0, fov.CurrentFovDegrees, 3);

        // Switch to Wide (88 deg)
        fov.Update(
            CockpitFovMode.Presets,
            wideJustPressed: true,
            normalJustPressed: false,
            zoomJustPressed: false,
            joystickAxisAvailable: false,
            joystickAxisValue: 0.0,
            deltaSeconds: 1.0 / 60.0);
        Assert.Equal(CockpitFovPreset.Wide, fov.ActivePreset);
        Assert.Equal(88.0, fov.TargetFovDegrees, 6);

        for (int i = 0; i < 90; i++)
        {
            fov.StepSmoothing(1.0 / 60.0);
            Assert.True(fov.CurrentFovDegrees <= 88.0 + 1e-6);
        }

        Assert.Equal(88.0, fov.CurrentFovDegrees, 3);

        // Immediate CLI override
        fov.SetImmediate(55.0);
        Assert.Equal(55.0, fov.CurrentFovDegrees, 6);
        Assert.Equal(55.0, fov.TargetFovDegrees, 6);
    }

    [Fact]
    public void CockpitFov_JoystickAxisMappingAndModePersistence_WorkCleanly()
    {
        Assert.Equal(42.0, CockpitFovModel.MapAxisToFovDegrees(0.0), 6);
        Assert.Equal(65.0, CockpitFovModel.MapAxisToFovDegrees(0.5), 6);
        Assert.Equal(88.0, CockpitFovModel.MapAxisToFovDegrees(1.0), 6);
        Assert.Equal(42.0, CockpitFovModel.MapAxisToFovDegrees(-0.5), 6);
        Assert.Equal(88.0, CockpitFovModel.MapAxisToFovDegrees(1.5), 6);
        Assert.Equal(72.0, CockpitFovModel.MapAxisToFovDegrees(double.NaN), 6);

        var fov = new CockpitFovModel();
        for (int i = 0; i < 120; i++)
        {
            fov.Update(
                CockpitFovMode.JoystickAxis,
                wideJustPressed: true, // ignored in joystick mode
                normalJustPressed: false,
                zoomJustPressed: false,
                joystickAxisAvailable: true,
                joystickAxisValue: 0.25,
                deltaSeconds: 1.0 / 60.0);
        }

        Assert.Equal(53.5, fov.TargetFovDegrees, 6);
        Assert.Equal(53.5, fov.CurrentFovDegrees, 3);

        Assert.Equal("presets", CockpitFovModel.ToConfigString(CockpitFovMode.Presets));
        Assert.Equal("joystick_axis", CockpitFovModel.ToConfigString(CockpitFovMode.JoystickAxis));
        Assert.Equal(CockpitFovMode.Presets, CockpitFovModel.ParseMode("presets"));
        Assert.Equal(CockpitFovMode.JoystickAxis, CockpitFovModel.ParseMode("joystick_axis"));
        Assert.Equal(CockpitFovMode.JoystickAxis, CockpitFovModel.ParseMode("1"));
        Assert.Equal(CockpitFovMode.Presets, CockpitFovModel.ParseMode("invalid"));
    }

    [Fact]
    public void CockpitFov_Update_AllocatesZeroBytes()
    {
        var fov = new CockpitFovModel();
        for (int i = 0; i < 100; i++)
        {
            fov.Update(CockpitFovMode.JoystickAxis, false, false, false, true, 0.5, 1.0 / 60.0);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                double axis = (i % 100) / 100.0;
                fov.Update(CockpitFovMode.JoystickAxis, false, false, false, true, axis, 1.0 / 60.0);
            }
        });

        Assert.Equal(0, allocated);
    }

    [Fact]
    public void TimeOfDay_PresetsAndCliRoundtrip_CoverDayThroughNight()
    {
        Assert.Equal(5, TimeOfDayModel.Presets.Length);
        Assert.Equal(12.0, TimeOfDayModel.Presets[0].UtcHours, 6);
        Assert.True(TimeOfDayModel.TryFindPresetById("night", out TimeOfDayPreset night));
        Assert.Equal(23.5, night.UtcHours, 6);
        Assert.Equal("23:30", TimeOfDayModel.FormatHourMinute(night.UtcHours));

        double[] roundtripValues = { 0.0, 5.5, 9.0, 12.0, 19.5, 23.5, 24.0 };
        foreach (double hours in roundtripValues)
        {
            string cli = TimeOfDayModel.FormatCliValue(hours);
            Assert.True(TimeOfDayModel.TryParseUtcHours(cli, out double parsed), cli);
            Assert.Equal(hours, parsed, 6);
        }

        Assert.False(TimeOfDayModel.TryParseUtcHours("-0.1", out _));
        Assert.False(TimeOfDayModel.TryParseUtcHours("24.1", out _));
        Assert.False(TimeOfDayModel.TryParseUtcHours("NaN", out _));
        Assert.Equal(4, TimeOfDayModel.FindPresetIndexForHours(23.5));
        Assert.Equal(-1, TimeOfDayModel.FindPresetIndexForHours(14.25));
    }

    [Fact]
    public void HudMessagePolicy_LegacyTextAndCompass_FollowHudVisibilityAndDefaults()
    {
        Assert.False(HudMessagePolicy.ShouldShowLegacyTelemetryText(hudVisible: true, debugTelemetryTextEnabled: false));
        Assert.False(HudMessagePolicy.ShouldShowLegacyTelemetryText(hudVisible: false, debugTelemetryTextEnabled: true));
        Assert.True(HudMessagePolicy.ShouldShowLegacyTelemetryText(hudVisible: true, debugTelemetryTextEnabled: true));

        Assert.True(HudMessagePolicy.ShouldShowCompassPanel(hudVisible: true, paused: false));
        Assert.False(HudMessagePolicy.ShouldShowCompassPanel(hudVisible: false, paused: false));
        Assert.False(HudMessagePolicy.ShouldShowCompassPanel(hudVisible: true, paused: true));
    }

    [Fact]
    public void FlightModelControlSources_ContainNoForbiddenTokens()
    {
        string repoRoot = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));
        string controlDir = Path.Combine(repoRoot, "src", "IronSkies.FlightModel", "Control");
        Assert.True(Directory.Exists(controlDir), controlDir);

        var forbidden = new Regex(@"\b(System\.Math|MathF|Parallel|Task\.Run|float)\b", RegexOptions.Compiled);
        foreach (string file in Directory.GetFiles(controlDir, "*.cs"))
        {
            string[] lines = File.ReadAllLines(file);
            for (int i = 0; i < lines.Length; i++)
            {
                string trimmed = lines[i].TrimStart();
                if (trimmed.StartsWith("//", StringComparison.Ordinal))
                {
                    continue;
                }

                Match match = forbidden.Match(lines[i]);
                Assert.False(match.Success, $"{Path.GetFileName(file)}:{i + 1} contains forbidden token '{match.Value}'");
            }
        }
    }
}
