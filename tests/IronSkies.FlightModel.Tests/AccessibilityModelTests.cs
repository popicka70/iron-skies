using IronSkies.FlightModel.Control;

namespace IronSkies.FlightModel.Tests;

public sealed class AccessibilityModelTests
{
    [Theory]
    [InlineData(ColorVisionMode.Default)]
    [InlineData(ColorVisionMode.Deuteranopia)]
    [InlineData(ColorVisionMode.Protanopia)]
    [InlineData(ColorVisionMode.Tritanopia)]
    public void AllColorVisionPalettesHaveBoundedChannelsAndStrictSeparation(ColorVisionMode mode)
    {
        AccessibilityPalette p1 = AccessibilityModel.PaletteFor(mode);
        AccessibilityPalette p2 = AccessibilityModel.PaletteFor(mode);
        Assert.Equal(p1, p2);
        Assert.Equal(mode, p1.Mode);

        AccessibilityRgba[] all =
        {
            p1.Friendly, p1.Hostile, p1.Caution, p1.Danger, p1.Accent,
            p1.TargetReticle, p1.Horizon, p1.TextPrimary, p1.TextMuted,
            p1.PanelBackground, p1.PanelBorder, p1.FocusHighlight,
        };

        foreach (AccessibilityRgba c in all)
        {
            Assert.InRange(c.R, 0.0, 1.0);
            Assert.InRange(c.G, 0.0, 1.0);
            Assert.InRange(c.B, 0.0, 1.0);
            Assert.InRange(c.A, 0.0, 1.0);
        }

        // Semantic tones must stay clearly separable on RGB channels.
        Assert.True(p1.Friendly.MaxChannelDelta(p1.Danger) >= 0.45, $"{mode}: Friendly vs Danger");
        Assert.True(p1.Friendly.MaxChannelDelta(p1.Caution) >= 0.45, $"{mode}: Friendly vs Caution");
        Assert.True(p1.Friendly.MaxChannelDelta(p1.Hostile) >= 0.45, $"{mode}: Friendly vs Hostile");
        Assert.True(p1.Caution.MaxChannelDelta(p1.Danger) >= 0.40, $"{mode}: Caution vs Danger");
        Assert.True(p1.TextPrimary.RelativeLuminance() - p1.PanelBackground.RelativeLuminance() >= 0.70,
            $"{mode}: text-vs-panel luminance contrast");
    }

    [Fact]
    public void ColorblindModesProvideDeficiencySpecificAxisContrast()
    {
        // Deuteranopia & Protanopia: Friendly must stay blue-dominant while Caution/Danger avoid blue collapse.
        AccessibilityPalette deut = AccessibilityModel.PaletteFor(ColorVisionMode.Deuteranopia);
        Assert.True(deut.Friendly.B - deut.Friendly.R >= 0.50);
        Assert.True(deut.Caution.R + deut.Caution.G - deut.Caution.B >= 1.20);
        Assert.True(deut.Friendly.B - deut.Danger.B >= 0.70);

        AccessibilityPalette prot = AccessibilityModel.PaletteFor(ColorVisionMode.Protanopia);
        Assert.True(prot.Friendly.B - prot.Friendly.R >= 0.60);
        Assert.True(prot.Danger.B - prot.Danger.G >= 0.40);
        Assert.True(prot.Caution.G - prot.Danger.G >= 0.50);

        // Tritanopia: Friendly stays cyan/teal while Caution & Danger are warm/crimson.
        AccessibilityPalette trit = AccessibilityModel.PaletteFor(ColorVisionMode.Tritanopia);
        Assert.True(trit.Friendly.G + trit.Friendly.B - trit.Friendly.R >= 1.20);
        Assert.True(trit.Danger.R - trit.Danger.B >= 0.60);
        Assert.True(trit.Caution.G - trit.Danger.G >= 0.35);
    }

    [Fact]
    public void ParseAndConfigRoundTripIsCaseInsensitiveAndSafe()
    {
        foreach (ColorVisionMode mode in Enum.GetValues<ColorVisionMode>())
        {
            string raw = AccessibilityModel.ToConfigString(mode);
            Assert.Equal(mode, AccessibilityModel.ParseColorVisionMode(raw));
            Assert.Equal(mode, AccessibilityModel.ParseColorVisionMode(raw.ToUpperInvariant()));
            Assert.False(string.IsNullOrWhiteSpace(AccessibilityModel.DisplayName(mode)));
        }

        Assert.Equal(ColorVisionMode.Default, AccessibilityModel.ParseColorVisionMode(null));
        Assert.Equal(ColorVisionMode.Default, AccessibilityModel.ParseColorVisionMode("unknown"));
    }

    [Fact]
    public void HighContrastAndUiTextScaleAreClampedDeterministically()
    {
        Assert.Equal(0.80, AccessibilityModel.ComputeBackdropAlpha(0.80, highContrast: false), 6);
        Assert.Equal(0.0, AccessibilityModel.ComputeBackdropAlpha(-0.5, highContrast: false), 6);
        Assert.Equal(1.0, AccessibilityModel.ComputeBackdropAlpha(1.5, highContrast: false), 6);

        double hcLow = AccessibilityModel.ComputeBackdropAlpha(0.20, highContrast: true);
        double hcMid = AccessibilityModel.ComputeBackdropAlpha(0.80, highContrast: true);
        double hcMax = AccessibilityModel.ComputeBackdropAlpha(1.50, highContrast: true);
        Assert.InRange(hcLow, AccessibilityModel.MinHighContrastBackdropAlpha, AccessibilityModel.MaxHighContrastBackdropAlpha);
        Assert.InRange(hcMid, AccessibilityModel.MinHighContrastBackdropAlpha, AccessibilityModel.MaxHighContrastBackdropAlpha);
        Assert.Equal(AccessibilityModel.MaxHighContrastBackdropAlpha, hcMax, 6);
        Assert.True(hcMid > 0.80);

        Assert.Equal(1.0, AccessibilityModel.ComputeBorderAlpha(0.5, highContrast: true), 6);
        Assert.Equal(0.5, AccessibilityModel.ComputeBorderAlpha(0.5, highContrast: false), 6);

        Assert.Equal(AccessibilityModel.MinUiTextScale, AccessibilityModel.ClampUiTextScale(0.2), 6);
        Assert.Equal(AccessibilityModel.MaxUiTextScale, AccessibilityModel.ClampUiTextScale(2.5), 6);
        Assert.Equal(AccessibilityModel.DefaultUiTextScale, AccessibilityModel.ClampUiTextScale(double.NaN), 6);
        Assert.Equal(1.15, AccessibilityModel.ClampUiTextScale(1.15), 6);
    }

    [Fact]
    public void AlertBannerOrdersCaptionsBySeverityAndPriority()
    {
        var model = new AccessibilityAlertBannerModel();
        model.Update(new AccessibilityAlertSignals(
            IsStalling: true,
            IsEngineOverheating: true,
            IsOnFire: true,
            IsLowFuel: true,
            IsGearInTransit: true,
            AreFlapsDeployed: true,
            DamageHitTriggered: true,
            IsWepBoostActive: true,
            DeltaSeconds: 0.1));

        Assert.Equal(8, model.ActiveCount);
        Assert.Equal(AlertSeverity.Critical, model.HighestSeverity);

        string[] expectedLabels =
        {
            AccessibilityAlertBannerModel.FireLabel,
            AccessibilityAlertBannerModel.StallLabel,
            AccessibilityAlertBannerModel.EngineOverheatLabel,
            AccessibilityAlertBannerModel.DamageHitLabel,
            AccessibilityAlertBannerModel.LowFuelLabel,
            AccessibilityAlertBannerModel.GearTransitLabel,
            AccessibilityAlertBannerModel.WepBoostLabel,
            AccessibilityAlertBannerModel.FlapsLabel,
        };

        AlertSeverity[] expectedSeverities =
        {
            AlertSeverity.Critical,
            AlertSeverity.Critical,
            AlertSeverity.Critical,
            AlertSeverity.Critical,
            AlertSeverity.Warning,
            AlertSeverity.Warning,
            AlertSeverity.Advisory,
            AlertSeverity.Advisory,
        };

        for (int i = 0; i < expectedLabels.Length; i++)
        {
            VisualCaptionEntry entry = model.GetEntry(i);
            Assert.Equal(expectedLabels[i], entry.Label);
            Assert.Equal(expectedSeverities[i], entry.Severity);
        }

        Assert.Contains("FIRE", model.FormattedBanner);
        Assert.Contains("STALL", model.FormattedBanner);
        Assert.Contains("FLAPS", model.FormattedBanner);
    }

    [Fact]
    public void DamageHitCaptionExpiresDeterministically()
    {
        var model = new AccessibilityAlertBannerModel();
        model.Update(new AccessibilityAlertSignals(
            IsStalling: false,
            IsEngineOverheating: false,
            IsOnFire: false,
            IsLowFuel: false,
            IsGearInTransit: false,
            AreFlapsDeployed: false,
            DamageHitTriggered: true,
            IsWepBoostActive: false,
            DeltaSeconds: 0.1));

        Assert.Equal(1, model.ActiveCount);
        Assert.Equal(AccessibilityAlertBannerModel.DamageHitLabel, model.FormattedBanner);

        // Still active at 2.0 s elapsed
        model.Update(new AccessibilityAlertSignals(false, false, false, false, false, false, false, false, 2.0));
        Assert.Equal(1, model.ActiveCount);

        // Expired after remaining 0.6 s
        model.Update(new AccessibilityAlertSignals(false, false, false, false, false, false, false, false, 0.6));
        Assert.Equal(0, model.ActiveCount);
        Assert.Equal(string.Empty, model.FormattedBanner);
    }

    [Fact]
    public void SteadyFlightAlertUpdatesAllocateZeroBytes()
    {
        var model = new AccessibilityAlertBannerModel();
        var calmSignals = new AccessibilityAlertSignals(
            IsStalling: false,
            IsEngineOverheating: false,
            IsOnFire: false,
            IsLowFuel: false,
            IsGearInTransit: false,
            AreFlapsDeployed: false,
            DamageHitTriggered: false,
            IsWepBoostActive: false,
            DeltaSeconds: 0.1);

        var steadyAlertSignals = new AccessibilityAlertSignals(
            IsStalling: false,
            IsEngineOverheating: false,
            IsOnFire: false,
            IsLowFuel: false,
            IsGearInTransit: false,
            AreFlapsDeployed: true,
            DamageHitTriggered: false,
            IsWepBoostActive: true,
            DeltaSeconds: 0.1);

        // Warm-up before measuring steady flight
        model.Update(in calmSignals);

        long calmAllocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                model.Update(in calmSignals);
                _ = model.FormattedBanner;
            }
        });
        Assert.Equal(0L, calmAllocated);

        // Warm-up steady active alert state, then measure steady ticks
        model.Update(in steadyAlertSignals);
        long steadyActiveAllocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                model.Update(in steadyAlertSignals);
                _ = model.FormattedBanner;
            }
        });
        Assert.Equal(0L, steadyActiveAllocated);
    }
}
