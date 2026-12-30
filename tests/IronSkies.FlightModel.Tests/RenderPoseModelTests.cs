using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class RenderPoseModelTests
{
    private const double Dt = 1.0 / 240.0;

    private static RenderPoseTrack Track(Vec3 p0, Quat q0, Vec3 p1, Quat q1, Vec3 velocity, Vec3 omegaBody)
    {
        var track = new RenderPoseTrack();
        track.BeginTick(p0, q0);
        track.EndTick(p1, q1, velocity, omegaBody);
        return track;
    }

    [Theory]
    [InlineData(0.0)]
    [InlineData(0.37)]
    [InlineData(0.999)]
    public void LatestModeReturnsTheLatestTickBitIdentically(double alpha)
    {
        Quat q0 = Quat.FromHeading(0.3);
        Quat q1 = Quat.FromAxisAngle(new Vec3(0.2, 1.0, 0.1), 0.01) * q0;
        RenderPoseTrack track = Track(new Vec3(1, 2, 3), q0, new Vec3(1.4, 2, 3), q1, new Vec3(96, 0, 0), new Vec3(0.5, 0, 0));

        RenderPose pose = track.Evaluate(RenderPoseMode.Latest, alpha, Dt);

        Assert.Equal(new Vec3(1.4, 2, 3), pose.Position);
        Assert.Equal(q1, pose.Orientation);
        Assert.Equal(0.0, RenderPoseModel.TimeOffsetSeconds(RenderPoseMode.Latest, alpha, Dt));
    }

    [Fact]
    public void InterpolateBlendsPreviousToLatestAtAlpha()
    {
        Quat q0 = Quat.FromHeading(0.0);
        Quat q1 = (Quat.FromAxisAngle(Vec3.UnitZ, -0.004) * q0).Normalized();
        RenderPoseTrack track = Track(Vec3.Zero, q0, new Vec3(0.4, 0, 0), q1, new Vec3(96, 0, 0), Vec3.Zero);

        Assert.Equal(Vec3.Zero, track.Evaluate(RenderPoseMode.Interpolate, 0.0, Dt).Position);
        Assert.Equal(new Vec3(0.4, 0, 0), track.Evaluate(RenderPoseMode.Interpolate, 1.0, Dt).Position);
        RenderPose mid = track.Evaluate(RenderPoseMode.Interpolate, 0.25, Dt);
        Assert.Equal(0.1, mid.Position.X, 12);
        Quat expected = (Quat.FromAxisAngle(Vec3.UnitZ, -0.001) * q0).Normalized();
        Assert.True(CockpitViewStabilizer.AngleBetweenRad(mid.Orientation, expected) < 1e-9);
        Assert.Equal(-0.75 * Dt, RenderPoseModel.TimeOffsetSeconds(RenderPoseMode.Interpolate, 0.25, Dt), 15);
    }

    [Fact]
    public void ExtrapolateAdvancesLatestByVelocityAndBodyRate()
    {
        Quat q = Quat.FromHeading(1.0);
        Vec3 velocity = new(30, 80, -2);
        Vec3 omega = new(0.6, 0.1, 0.0);
        RenderPoseTrack track = Track(new Vec3(9.875, 19.667, 500.008), q, new Vec3(10, 20, 500), q, velocity, omega);

        RenderPose pose = track.Evaluate(RenderPoseMode.Extrapolate, 0.5, Dt);

        Vec3 expected = new Vec3(10, 20, 500) + velocity * (0.5 * Dt);
        Assert.Equal(0.0, (pose.Position - expected).Length, 12);
        Quat expectedQ = Quat.Integrate(q, omega, 0.5 * Dt);
        Assert.True(CockpitViewStabilizer.AngleBetweenRad(pose.Orientation, expectedQ) < 1e-12);
        Assert.Equal(0.5 * Dt, RenderPoseModel.TimeOffsetSeconds(RenderPoseMode.Extrapolate, 0.5, Dt), 15);
    }

    [Fact]
    public void ShownMotionPerFrameEqualsElapsedRenderTimeAtConstantVelocity()
    {
        // 57 fps against 240 Hz ticks: 4 or 5 ticks per frame. The latest tick shows whole
        // ticks; interpolate and extrapolate show exactly the elapsed render time.
        Vec3 velocity = new(100, 0, 0);
        double frame = 1.0 / 57.0;
        foreach (RenderPoseMode mode in new[] { RenderPoseMode.Interpolate, RenderPoseMode.Extrapolate })
        {
            double clock = 0.0;
            long tick = 0;
            double? lastX = null;
            for (int f = 0; f < 200; f++)
            {
                clock += frame;
                long ticks = (long)System.Math.Floor(clock / Dt) - tick;
                var track = new RenderPoseTrack();
                tick += ticks;
                track.BeginTick(velocity * ((tick - 1) * Dt), Quat.Identity);
                track.EndTick(velocity * (tick * Dt), Quat.Identity, velocity, Vec3.Zero);
                double alpha = clock / Dt - tick;
                double x = track.Evaluate(mode, alpha, Dt).Position.X;
                if (lastX is { } previous)
                {
                    Assert.Equal(frame * 100.0, x - previous, 9);
                }

                lastX = x;
            }
        }
    }

    [Fact]
    public void LargeStepSnapsToLatest()
    {
        Quat q = Quat.FromHeading(0.0);
        RenderPoseTrack moved = Track(Vec3.Zero, q, new Vec3(500, 0, 0), q, new Vec3(100, 0, 0), Vec3.Zero);
        Assert.Equal(new Vec3(500, 0, 0), moved.Evaluate(RenderPoseMode.Interpolate, 0.3, Dt).Position);

        Quat turned = Quat.FromHeading(1.2);
        RenderPoseTrack rotated = Track(Vec3.Zero, q, new Vec3(0.4, 0, 0), turned, new Vec3(100, 0, 0), Vec3.Zero);
        RenderPose pose = rotated.Evaluate(RenderPoseMode.Interpolate, 0.3, Dt);
        Assert.Equal(new Vec3(0.4, 0, 0), pose.Position);
        Assert.Equal(turned, pose.Orientation);
    }

    [Fact]
    public void StillBodyIsNotExtrapolatedByAStaleVelocity()
    {
        Quat q = Quat.FromHeading(0.5);
        RenderPoseTrack track = Track(new Vec3(5, 5, 5), q, new Vec3(5, 5, 5), q, new Vec3(80, 0, 0), new Vec3(1, 0, 0));

        RenderPose pose = track.Evaluate(RenderPoseMode.Extrapolate, 0.9, Dt);

        Assert.Equal(new Vec3(5, 5, 5), pose.Position);
        Assert.Equal(q, pose.Orientation);
    }

    [Fact]
    public void WithoutPreviousStateTheLatestIsDrawn()
    {
        var track = new RenderPoseTrack();
        Quat q = Quat.FromHeading(0.2);
        track.EndTick(new Vec3(1, 1, 1), q, new Vec3(50, 0, 0), Vec3.Zero);

        Assert.Equal(new Vec3(1, 1, 1), track.Evaluate(RenderPoseMode.Interpolate, 0.5, Dt).Position);
        track.Reset();
        Assert.False(track.HasLatest);
    }

    [Fact]
    public void SlerpMatchesTheAxisAngleBlend()
    {
        Quat a = Quat.FromHeading(0.1);
        Quat b = (Quat.FromAxisAngle(new Vec3(0.3, 0.2, 1.0), 0.9) * a).Normalized();
        Quat mid = RenderPoseModel.Slerp(a, b, 0.5);
        Quat expected = (Quat.FromAxisAngle(new Vec3(0.3, 0.2, 1.0), 0.45) * a).Normalized();
        Assert.True(CockpitViewStabilizer.AngleBetweenRad(mid, expected) < 1e-9);
        // Shortest arc through the double cover.
        Quat negB = new(-b.X, -b.Y, -b.Z, -b.W);
        Assert.True(CockpitViewStabilizer.AngleBetweenRad(RenderPoseModel.Slerp(a, negB, 0.5), expected) < 1e-9);
    }

    [Theory]
    [InlineData("latest", RenderPoseMode.Latest)]
    [InlineData("Interpolate", RenderPoseMode.Interpolate)]
    [InlineData(" extrapolate ", RenderPoseMode.Extrapolate)]
    public void ParsesModes(string text, RenderPoseMode expected)
    {
        Assert.True(RenderPoseModel.TryParse(text, out RenderPoseMode mode));
        Assert.Equal(expected, mode);
        Assert.False(RenderPoseModel.TryParse("smooth", out _));
        Assert.False(RenderPoseModel.TryParse(null, out _));
    }

    [Fact]
    public void EvaluateDoesNotAllocate()
    {
        Quat q0 = Quat.FromHeading(0.0);
        Quat q1 = (Quat.FromAxisAngle(Vec3.UnitY, 0.01) * q0).Normalized();
        RenderPoseTrack track = Track(Vec3.Zero, q0, new Vec3(0.4, 0, 0), q1, new Vec3(96, 0, 0), new Vec3(0, 2, 0));
        double sink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                track.BeginTick(new Vec3(i, 0, 0), q0);
                track.EndTick(new Vec3(i + 0.4, 0, 0), q1, new Vec3(96, 0, 0), new Vec3(0, 2, 0));
                sink += track.Evaluate(RenderPoseMode.Interpolate, i * 0.001, Dt).Position.X;
                sink += track.Evaluate(RenderPoseMode.Extrapolate, i * 0.001, Dt).Orientation.W;
                sink += RenderPoseModel.TimeOffsetSeconds(RenderPoseMode.Interpolate, 0.5, Dt);
            }
        });

        Assert.True(double.IsFinite(sink));
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void RebaseContinuouslyPreservesExtrapolationAndStopsWhenStationary()
    {
        Quat q = Quat.FromHeading(0.75);
        Vec3 velocity = new(130.0, -40.0, 5.0);
        Vec3 omega = new(0.25, -0.15, 0.08);
        Vec3 pos = new(1200.0, -500.0, 1500.0);

        var track = new RenderPoseTrack();
        track.RebaseContinuously(pos, q, velocity, omega, Dt);

        // Extrapolate keeps advancing smoothly past the reconciled tick instead of dropping to h=0.
        const double alpha = 0.72;
        RenderPose extrap = track.Evaluate(RenderPoseMode.Extrapolate, alpha, Dt);
        Vec3 expectedExtrap = pos + velocity * (alpha * Dt);
        Quat expectedExtrapOri = Quat.Integrate(q, omega, alpha * Dt);
        Assert.True((extrap.Position - expectedExtrap).Length < 1e-11);
        Assert.True(CockpitViewStabilizer.AngleBetweenRad(extrap.Orientation, expectedExtrapOri) < 1e-11);

        // Interpolate also advances continuously along the reconciled trajectory.
        RenderPose interp = track.Evaluate(RenderPoseMode.Interpolate, alpha, Dt);
        Vec3 expectedInterp = pos + velocity * ((alpha - 1.0) * Dt);
        Assert.True((interp.Position - expectedInterp).Length < 1e-11);

        // A stationary body stays locked at its pose with zero drift.
        track.RebaseContinuously(pos, q, Vec3.Zero, Vec3.Zero, Dt);
        RenderPose still = track.Evaluate(RenderPoseMode.Extrapolate, alpha, Dt);
        Assert.Equal(pos, still.Position);
        Assert.Equal(q, still.Orientation);
    }

    [Fact]
    public void RebaseContinuouslyWithErrorSmootherHasZeroReconciliationFrameHitch()
    {
        // Simulates a 1.5 m server reconciliation arriving mid-frame at alpha = 0.85:
        // capturing the extrapolated old visual pose, rebasing continuously, and capturing the
        // smoother delta against the new extrapolated pose preserves exact C0 visual continuity
        // on the reconciliation frame and advances smoothly on the next tick.
        const double alpha = 0.85;
        Vec3 vel = new(150.0, 0.0, 0.0);
        Quat q = Quat.FromHeading(0.2);

        var track = new RenderPoseTrack();
        track.BeginTick(new Vec3(100.0, 0.0, 1000.0), q);
        track.EndTick(new Vec3(100.0, 0.0, 1000.0) + vel * Dt, q, vel, Vec3.Zero);

        var smoother = new RenderPoseErrorSmoother();
        RenderPose oldBase = track.Evaluate(RenderPoseMode.Extrapolate, alpha, Dt);
        smoother.Apply(oldBase.Position, oldBase.Orientation, out Vec3 oldVisPos, out Quat oldVisOri);

        // Server correction shifts physics -1.5 m along track.
        Vec3 reconciledPos = new Vec3(100.0 - 1.5, 0.0, 1000.0) + vel * Dt;
        track.RebaseContinuously(reconciledPos, q, vel, Vec3.Zero, Dt);
        RenderPose newBase = track.Evaluate(RenderPoseMode.Extrapolate, alpha, Dt);
        smoother.CaptureCorrection(oldVisPos, oldVisOri, newBase.Position, newBase.Orientation);

        // Same frame: rendered pose is bit-continuous with oldVisPos (zero backward jump).
        smoother.Apply(newBase.Position, newBase.Orientation, out Vec3 renderedNow, out Quat renderedNowOri);
        Assert.True((renderedNow - oldVisPos).Length < 1e-11);
        Assert.True(CockpitViewStabilizer.AngleBetweenRad(renderedNowOri, oldVisOri) < 1e-11);

        // Next tick at same alpha without decay moves forward by exact vel * Dt (zero forward spike).
        track.BeginTick(reconciledPos, q);
        track.EndTick(reconciledPos + vel * Dt, q, vel, Vec3.Zero);
        RenderPose nextBase = track.Evaluate(RenderPoseMode.Extrapolate, alpha, Dt);
        smoother.Apply(nextBase.Position, nextBase.Orientation, out Vec3 renderedNext, out _);
        Assert.True((renderedNext - (oldVisPos + vel * Dt)).Length < 1e-11);
    }
}
