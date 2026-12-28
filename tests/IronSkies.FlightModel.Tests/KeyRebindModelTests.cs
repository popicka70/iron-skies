using IronSkies.FlightModel.Input;

namespace IronSkies.FlightModel.Tests;

public sealed class KeyRebindModelTests
{
    [Fact]
    public void ConflictTracker_AcceptsUnconflictedAndAutoYieldsLookDefault()
    {
        var tracker = new KeyRebindConflictTracker();

        Assert.Equal(
            RebindConflictResolution.Accept,
            tracker.Evaluate("key:46:2", hasConflict: false));

        Assert.Equal(
            RebindConflictResolution.AutoYieldConflict,
            tracker.Evaluate("key:4194442:0", hasConflict: true, conflictIsUncustomizedLookDefault: true));
    }

    [Fact]
    public void ConflictTracker_PromptsOnceThenConfirmsOverwriteOnRepeatedPress()
    {
        var tracker = new KeyRebindConflictTracker();

        // First press of conflicting chord prompts without cancelling.
        Assert.Equal(
            RebindConflictResolution.PromptOverwrite,
            tracker.Evaluate("key:46:2", hasConflict: true));

        // Pressing a different conflicting input resets and prompts for the new input.
        Assert.Equal(
            RebindConflictResolution.PromptOverwrite,
            tracker.Evaluate("jbtn:0:14", hasConflict: true));

        // Pressing that same conflicting input a second time confirms stealing the binding.
        Assert.Equal(
            RebindConflictResolution.ConfirmOverwrite,
            tracker.Evaluate("jbtn:0:14", hasConflict: true));

        // Subsequent conflict starts fresh at PromptOverwrite.
        Assert.Equal(
            RebindConflictResolution.PromptOverwrite,
            tracker.Evaluate("jbtn:0:14", hasConflict: true));
    }

    [Fact]
    public void AxisDigitalTrigger_IgnoresParkedThrottleAndDetectsDeliberateRockerPush()
    {
        // Parked throttle at -1.0 or +1.0 must never false-trigger when noise jitters around it.
        Assert.False(AxisDigitalTriggerModel.TryDetectBindTrigger(-1.0, -0.98, out _));
        Assert.False(AxisDigitalTriggerModel.TryDetectBindTrigger(1.0, 0.95, out _));
        Assert.False(AxisDigitalTriggerModel.TryDetectBindTrigger(0.0, 0.45, out _));

        // Spring-centered rocker paddle pushed right (+1) or left (-1) triggers cleanly.
        Assert.True(AxisDigitalTriggerModel.TryDetectBindTrigger(0.0, 0.85, out int dirRight));
        Assert.Equal(1, dirRight);

        Assert.True(AxisDigitalTriggerModel.TryDetectBindTrigger(0.02, -0.82, out int dirLeft));
        Assert.Equal(-1, dirLeft);

        // NaN / Infinity inputs are rejected safely.
        Assert.False(AxisDigitalTriggerModel.TryDetectBindTrigger(double.NaN, 0.9, out _));
        Assert.False(AxisDigitalTriggerModel.TryDetectBindTrigger(0.0, double.PositiveInfinity, out _));
    }

    [Fact]
    public void AxisDigitalTrigger_HandlesAsymmetricRestingBiasAndFallbackBaseline()
    {
        // Slightly biased spring-centered rocker (resting at +0.15) binds cleanly in both halves.
        Assert.True(AxisDigitalTriggerModel.TryDetectBindTrigger(0.15, 0.58, out int dirRight));
        Assert.Equal(1, dirRight);
        Assert.True(AxisDigitalTriggerModel.TryDetectBindTrigger(0.15, -0.82, out int dirLeft));
        Assert.Equal(-1, dirLeft);

        // Fallback baseline keeps small near-center jitter but resets mid-stroke values to 0.0.
        Assert.Equal(0.08, AxisDigitalTriggerModel.ResolveFallbackBaseline(0.08), 1e-12);
        Assert.Equal(-0.20, AxisDigitalTriggerModel.ResolveFallbackBaseline(-0.20), 1e-12);
        Assert.Equal(0.0, AxisDigitalTriggerModel.ResolveFallbackBaseline(0.45), 1e-12);
        Assert.Equal(0.0, AxisDigitalTriggerModel.ResolveFallbackBaseline(double.NaN), 1e-12);
    }

    [Fact]
    public void AxisHalfCaptureLatch_RequiresReleaseBeforeSecondTriggerForConflictConfirm()
    {
        var latch = new AxisHalfCaptureLatch();

        // First push past threshold fires once, then consecutive samples stay suppressed while held.
        Assert.True(latch.TryTriggerEdge(0, 4, 0.0, 0.58, out int dir1));
        Assert.Equal(1, dir1);
        Assert.False(latch.TryTriggerEdge(0, 4, 0.0, 0.72, out _));
        Assert.False(latch.TryTriggerEdge(0, 4, 0.0, 0.95, out _));
        Assert.False(latch.TryTriggerEdge(0, 4, 0.0, 0.45, out _));

        // Relaxing below ReleaseThreshold (0.42) unlatches so a deliberate second push confirms overwrite.
        Assert.False(latch.TryTriggerEdge(0, 4, 0.0, 0.20, out _));
        Assert.True(latch.TryTriggerEdge(0, 4, 0.0, 0.62, out int dir2));
        Assert.Equal(1, dir2);

        // Swinging directly to the opposite half unlatches and fires immediately.
        Assert.True(latch.TryTriggerEdge(0, 4, 0.0, -0.80, out int dirLeft));
        Assert.Equal(-1, dirLeft);
    }

    [Fact]
    public void AxisDigitalTrigger_UsesHysteresisDuringFlight()
    {
        // Rising edge requires >= PressThreshold (0.55).
        Assert.False(AxisDigitalTriggerModel.IsPressed(0.50, +1, wasPressed: false));
        Assert.True(AxisDigitalTriggerModel.IsPressed(0.60, +1, wasPressed: false));

        // Held state stays active down to ReleaseThreshold (0.42), then releases cleanly.
        Assert.True(AxisDigitalTriggerModel.IsPressed(0.45, +1, wasPressed: true));
        Assert.False(AxisDigitalTriggerModel.IsPressed(0.35, +1, wasPressed: true));

        // Negative half works symmetrically (e.g. rocker left -> TrimRudderLeft).
        Assert.False(AxisDigitalTriggerModel.IsPressed(-0.50, -1, wasPressed: false));
        Assert.True(AxisDigitalTriggerModel.IsPressed(-0.62, -1, wasPressed: false));
        Assert.True(AxisDigitalTriggerModel.IsPressed(-0.46, -1, wasPressed: true));
        Assert.False(AxisDigitalTriggerModel.IsPressed(-0.30, -1, wasPressed: true));
    }
}
