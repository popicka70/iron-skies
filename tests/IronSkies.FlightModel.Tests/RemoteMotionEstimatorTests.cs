using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class RemoteMotionEstimatorTests
{
    [Theory]
    [InlineData(1u)]
    [InlineData(3u)]
    [InlineData(10u)]
    public void RecoversVelocityAndBodyRates_AtEverySnapshotTier(uint tickStep)
    {
        var velocity = new Vec3(90.0, -40.0, -65.0);
        const double rollRate = 1.2;
        var estimator = new RemoteMotionEstimator();
        for (uint tick = 100; tick <= 160; tick += tickStep)
        {
            double t = (tick - 100) / 30.0;
            // Same 0.5 m lattice as the globe wire format.
            Vec3 position = GlobeNetProtocol.QuantizePosition(velocity * t);
            estimator.Push(tick, position, Quat.FromAxisAngle(new Vec3(1.0, 0.0, 0.0), rollRate * t));
        }

        Assert.InRange((estimator.Velocity - velocity).Length, 0.0, 6.0);
        Assert.InRange(estimator.BodyRates.X, rollRate * 0.95, rollRate * 1.05);
        Assert.InRange(System.Math.Abs(estimator.BodyRates.Y) + System.Math.Abs(estimator.BodyRates.Z), 0.0, 1e-9);
    }

    [Fact]
    public void ResetAndLongGaps_DoNotProduceATeleportVelocity()
    {
        var estimator = new RemoteMotionEstimator();
        estimator.Push(10, Vec3.Zero, Quat.Identity);
        estimator.Push(20, new Vec3(30.0, 0.0, 0.0), Quat.Identity);
        Assert.InRange(estimator.Velocity.X, 89.9, 90.1);

        estimator.Push(20 + RemoteMotionEstimator.MaxGapTicks + 1, new Vec3(9000.0, 0.0, 0.0), Quat.Identity);
        Assert.InRange(estimator.Velocity.X, 89.9, 90.1);

        estimator.Reset();
        estimator.Push(100, new Vec3(-5000.0, 0.0, 0.0), Quat.Identity);
        Assert.Equal(0.0, estimator.Velocity.Length);
    }
}
