using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class PromoCameraModelTests
{
    [Fact]
    public void Keyframes_HoldPlateausAndSmoothlyPan()
    {
        CockpitLookKeyframe[] frames =
        {
            new(0.0, 0.0, -5.0),
            new(3.0, 0.0, -5.0),
            new(6.0, -60.0, -15.0),
            new(9.0, -60.0, -15.0),
            new(12.0, 30.0, 5.0),
        };

        PromoCameraModel.EvaluateCockpitLookKeyframes(1.5, frames, out double yHold, out double pHold);
        Assert.Equal(0.0, yHold, 1e-9);
        Assert.Equal(-5.0 * DeterministicMath.DegToRad, pHold, 1e-9);

        PromoCameraModel.EvaluateCockpitLookKeyframes(4.5, frames, out double yMid, out double pMid);
        Assert.Equal(-30.0 * DeterministicMath.DegToRad, yMid, 1e-9);
        Assert.Equal(-10.0 * DeterministicMath.DegToRad, pMid, 1e-9);

        PromoCameraModel.EvaluateCockpitLookKeyframes(7.5, frames, out double yHold2, out double pHold2);
        Assert.Equal(-60.0 * DeterministicMath.DegToRad, yHold2, 1e-9);
        Assert.Equal(-15.0 * DeterministicMath.DegToRad, pHold2, 1e-9);

        PromoCameraModel.EvaluateCockpitLookKeyframes(20.0, frames, out double yEnd, out double pEnd);
        Assert.Equal(30.0 * DeterministicMath.DegToRad, yEnd, 1e-9);
        Assert.Equal(5.0 * DeterministicMath.DegToRad, pEnd, 1e-9);
    }

    [Fact]
    public void Sway_StaysWithinConfiguredAmplitudesAndNeckLimits()
    {
        for (int i = 0; i <= 100; i++)
        {
            double t = i * 0.25;
            PromoCameraModel.EvaluateCockpitLookSway(
                t, 0.0, -0.08, 35.0, 12.0, 14.0,
                out double yaw, out double pitch);
            Assert.InRange(yaw, -35.01 * DeterministicMath.DegToRad, 35.01 * DeterministicMath.DegToRad);
            Assert.InRange(pitch, -0.08 - 12.01 * DeterministicMath.DegToRad, -0.08 + 12.01 * DeterministicMath.DegToRad);
        }
    }

    [Fact]
    public void Fixation_TracksRightPassCorrectlyWithNeckClampAndBlends()
    {
        // Aircraft flying North (+Y in ENU), level.
        Quat north = Quat.FromHeading(0.0);
        Vec3 target = new(180.0, 600.0, 10.0);

        // Ahead-right: positive body Y -> negative cockpit yaw (look right) and negative pitch (look down).
        PromoCameraModel.ComputeCockpitFixationAnglesEnu(
            new Vec3(0.0, 0.0, 160.0), target, north,
            elapsedSec: 4.0, blendInSec: 1.5, returnToBaseAtSec: 0.0,
            baseYawRad: 0.0, basePitchRad: -0.08,
            out double yawAhead, out double pitchAhead);
        Assert.True(yawAhead < 0.0, "Target on starboard side must produce negative cockpit yaw");
        Assert.True(pitchAhead < 0.0, "Target below aircraft must produce negative cockpit pitch");

        // Directly abeam right: yaw ~ -90 deg.
        PromoCameraModel.ComputeCockpitFixationAnglesEnu(
            new Vec3(0.0, 600.0, 160.0), target, north,
            elapsedSec: 6.0, blendInSec: 1.5, returnToBaseAtSec: 0.0,
            baseYawRad: 0.0, basePitchRad: -0.08,
            out double yawAbeam, out double pitchAbeam);
        Assert.Equal(-90.0 * DeterministicMath.DegToRad, yawAbeam, 1e-3);
        Assert.True(pitchAbeam < -30.0 * DeterministicMath.DegToRad);

        // Far behind right: clamped to -145 deg neck limit.
        PromoCameraModel.ComputeCockpitFixationAnglesEnu(
            new Vec3(0.0, 1600.0, 160.0), target, north,
            elapsedSec: 9.0, blendInSec: 1.5, returnToBaseAtSec: 0.0,
            baseYawRad: 0.0, basePitchRad: -0.08,
            out double yawBehind, out _);
        Assert.InRange(yawBehind, -CockpitLookModel.MaxYawRadians - 1e-9, -110.0 * DeterministicMath.DegToRad);

        // Return to base after returnToBaseAtSec + FixationReturnDurationSeconds.
        PromoCameraModel.ComputeCockpitFixationAnglesEnu(
            new Vec3(0.0, 1600.0, 160.0), target, north,
            elapsedSec: 14.0, blendInSec: 1.5, returnToBaseAtSec: 11.5,
            baseYawRad: 0.0, basePitchRad: -0.08,
            out double yawReturned, out double pitchReturned);
        Assert.Equal(0.0, yawReturned, 1e-9);
        Assert.Equal(-0.08, pitchReturned, 1e-9);
    }

    [Fact]
    public void BombBayCutHelper_TriggersAtThresholdOnlyWhenPositive()
    {
        Assert.False(PromoCameraModel.ShouldCutBombBayToImpact(10.0, 0.0));
        Assert.False(PromoCameraModel.ShouldCutBombBayToImpact(11.9, 12.0));
        Assert.True(PromoCameraModel.ShouldCutBombBayToImpact(12.0, 12.0));
    }
}
