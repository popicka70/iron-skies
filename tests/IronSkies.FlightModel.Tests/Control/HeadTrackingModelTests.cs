using System.Buffers.Binary;
using System.Net;
using System.Net.Sockets;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests.Control;

public sealed class HeadTrackingModelTests
{
    private static void WriteOpenTrackPacket(
        Span<byte> buffer,
        double xCm,
        double yCm,
        double zCm,
        double yawDeg,
        double pitchDeg,
        double rollDeg)
    {
        BinaryPrimitives.WriteDoubleLittleEndian(buffer.Slice(0, 8), xCm);
        BinaryPrimitives.WriteDoubleLittleEndian(buffer.Slice(8, 8), yCm);
        BinaryPrimitives.WriteDoubleLittleEndian(buffer.Slice(16, 8), zCm);
        BinaryPrimitives.WriteDoubleLittleEndian(buffer.Slice(24, 8), yawDeg);
        BinaryPrimitives.WriteDoubleLittleEndian(buffer.Slice(32, 8), pitchDeg);
        BinaryPrimitives.WriteDoubleLittleEndian(buffer.Slice(40, 8), rollDeg);
    }

    [Fact]
    public void TryParseOpenTrackUdp_DecodesLittleEndianDoublesAccurately()
    {
        Span<byte> packet = stackalloc byte[HeadTrackingPacketParser.OpenTrackPacketBytes];
        WriteOpenTrackPacket(packet, -12.5, 4.25, -10.75, 45.0, 10.5, -18.0);

        bool ok = HeadTrackingPacketParser.TryParseOpenTrackUdp(packet, 12.345, out HeadTrackingRawSample sample);

        Assert.True(ok);
        Assert.Equal(-12.5, sample.XCm, 12);
        Assert.Equal(4.25, sample.YCm, 12);
        Assert.Equal(-10.75, sample.ZCm, 12);
        Assert.Equal(45.0, sample.YawDeg, 12);
        Assert.Equal(10.5, sample.PitchDeg, 12);
        Assert.Equal(-18.0, sample.RollDeg, 12);
        Assert.Equal(12.345, sample.TimestampSeconds, 12);
    }

    [Theory]
    [InlineData(0)]
    [InlineData(47)]
    [InlineData(49)]
    public void TryParseOpenTrackUdp_RejectsInvalidLengths(int length)
    {
        byte[] packet = new byte[length];
        bool ok = HeadTrackingPacketParser.TryParseOpenTrackUdp(packet, 1.0, out HeadTrackingRawSample sample);

        Assert.False(ok);
        Assert.Equal(default, sample);
    }

    [Fact]
    public void TryParseOpenTrackUdp_RejectsNonFiniteFieldsAndTimestamp()
    {
        Span<byte> packet = stackalloc byte[HeadTrackingPacketParser.OpenTrackPacketBytes];

        double[] badValues = { double.NaN, double.PositiveInfinity, double.NegativeInfinity };
        foreach (double bad in badValues)
        {
            for (int field = 0; field < 6; field++)
            {
                double[] fields = { 1.0, 2.0, 3.0, 4.0, 5.0, 6.0 };
                fields[field] = bad;
                WriteOpenTrackPacket(packet, fields[0], fields[1], fields[2], fields[3], fields[4], fields[5]);
                Assert.False(HeadTrackingPacketParser.TryParseOpenTrackUdp(packet, 1.0, out _));
            }

            WriteOpenTrackPacket(packet, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0);
            Assert.False(HeadTrackingPacketParser.TryParseOpenTrackUdp(packet, bad, out _));
        }
    }

    [Fact]
    public void Evaluate_MapsAxesAndClampsYawPitchAndRoll()
    {
        var model = new HeadTrackingModel();

        // OpenTrack +Yaw (right) -> -YawRad; +Pitch (up) -> +PitchRad; +Roll (right) -> -0.5*RollRad
        model.UpdateSample(new HeadTrackingRawSample(0.0, 0.0, 0.0, 45.0, 10.0, 12.0, 1.0));
        HeadTrackingPose pose = model.Evaluate(1.05, CockpitHeadBox.TightFighter, translationEnabled: true, rollEnabled: true);

        Assert.True(pose.IsActive);
        Assert.Equal(-45.0 * DeterministicMath.DegToRad, pose.YawRad, 12);
        Assert.Equal(10.0 * DeterministicMath.DegToRad, pose.PitchRad, 12);
        Assert.Equal(-6.0 * DeterministicMath.DegToRad, pose.RollRad, 12);

        // Extreme yaw (+180 -> -145°), pitch (+90 -> 1.25 rad; -90 -> -0.9 rad), roll (+90 -> -25°)
        model.UpdateSample(new HeadTrackingRawSample(0.0, 0.0, 0.0, 180.0, 90.0, 90.0, 2.0));
        HeadTrackingPose posMax = model.Evaluate(2.01, CockpitHeadBox.TightFighter, translationEnabled: true, rollEnabled: true);
        Assert.Equal(-CockpitLookModel.MaxYawRadians, posMax.YawRad, 12);
        Assert.Equal(CockpitLookModel.MaxPitchRadians, posMax.PitchRad, 12);
        Assert.Equal(-HeadTrackingModel.MaxRollRadians, posMax.RollRad, 12);

        model.UpdateSample(new HeadTrackingRawSample(0.0, 0.0, 0.0, -180.0, -90.0, -90.0, 3.0));
        HeadTrackingPose negMax = model.Evaluate(3.01, CockpitHeadBox.TightFighter, translationEnabled: true, rollEnabled: true);
        Assert.Equal(CockpitLookModel.MaxYawRadians, negMax.YawRad, 12);
        Assert.Equal(CockpitLookModel.MinPitchRadians, negMax.PitchRad, 12);
        Assert.Equal(HeadTrackingModel.MaxRollRadians, negMax.RollRad, 12);

        // Roll disabled zeroes roll cleanly
        HeadTrackingPose noRoll = model.Evaluate(3.01, CockpitHeadBox.TightFighter, translationEnabled: true, rollEnabled: false);
        Assert.Equal(0.0, noRoll.RollRad, 12);
    }

    [Fact]
    public void CockpitHeadBox_ForAircraftId_AndTranslationClamping()
    {
        Assert.Equal(CockpitHeadBox.TightFighter, CockpitHeadBox.ForAircraftId("spitfire-mk9"));
        Assert.Equal(CockpitHeadBox.TightFighter, CockpitHeadBox.ForAircraftId("bf109-g6"));
        Assert.Equal(CockpitHeadBox.TightFighter, CockpitHeadBox.ForAircraftId("fw190-a8"));
        Assert.Equal(CockpitHeadBox.TightFighter, CockpitHeadBox.ForAircraftId("me262-a1a"));
        Assert.Equal(CockpitHeadBox.TightFighter, CockpitHeadBox.ForAircraftId(null));
        Assert.Equal(CockpitHeadBox.TightFighter, CockpitHeadBox.ForAircraftId("unknown-type"));

        Assert.Equal(CockpitHeadBox.BubbleCanopyFighter, CockpitHeadBox.ForAircraftId("p51d-25"));
        Assert.Equal(CockpitHeadBox.BubbleCanopyFighter, CockpitHeadBox.ForAircraftId("P47D-25"));
        Assert.Equal(CockpitHeadBox.BubbleCanopyFighter, CockpitHeadBox.ForAircraftId("tempest-v"));
        Assert.Equal(CockpitHeadBox.BubbleCanopyFighter, CockpitHeadBox.ForAircraftId("typhoon-1b"));

        Assert.Equal(CockpitHeadBox.TwinCockpit, CockpitHeadBox.ForAircraftId("mosquito-fb6"));
        Assert.Equal(CockpitHeadBox.TwinCockpit, CockpitHeadBox.ForAircraftId("p38j"));
        Assert.Equal(CockpitHeadBox.TwinCockpit, CockpitHeadBox.ForAircraftId("b24j"));
        Assert.Equal(CockpitHeadBox.TwinCockpit, CockpitHeadBox.ForAircraftId("halifax-b3"));
        Assert.Equal(CockpitHeadBox.TwinCockpit, CockpitHeadBox.ForAircraftId("ar234-b2"));

        var model = new HeadTrackingModel();
        model.UpdateSample(new HeadTrackingRawSample(-50.0, 50.0, -50.0, 0.0, 0.0, 0.0, 1.0));
        HeadTrackingPose clampedTight = model.Evaluate(1.1, CockpitHeadBox.TightFighter, translationEnabled: true, rollEnabled: true);
        Assert.Equal(-0.11, clampedTight.OffsetXM, 12);
        Assert.Equal(0.08, clampedTight.OffsetYM, 12);
        Assert.Equal(-0.16, clampedTight.OffsetZM, 12);

        model.UpdateSample(new HeadTrackingRawSample(50.0, -50.0, 50.0, 0.0, 0.0, 0.0, 2.0));
        HeadTrackingPose clampedBubble = model.Evaluate(2.1, CockpitHeadBox.BubbleCanopyFighter, translationEnabled: true, rollEnabled: true);
        Assert.Equal(0.14, clampedBubble.OffsetXM, 12);
        Assert.Equal(-0.08, clampedBubble.OffsetYM, 12);
        Assert.Equal(0.08, clampedBubble.OffsetZM, 12);

        HeadTrackingPose noTrans = model.Evaluate(2.1, CockpitHeadBox.BubbleCanopyFighter, translationEnabled: false, rollEnabled: true);
        Assert.Equal(0.0, noTrans.OffsetXM, 12);
        Assert.Equal(0.0, noTrans.OffsetYM, 12);
        Assert.Equal(0.0, noTrans.OffsetZM, 12);
    }

    [Fact]
    public void Recenter_Pause_Timeout_AndBackwardsTimestamp_WorkAsSpecified()
    {
        var model = new HeadTrackingModel();
        Assert.False(model.Evaluate(1.0, CockpitHeadBox.TightFighter, true, true).IsActive);

        model.UpdateSample(new HeadTrackingRawSample(5.0, -2.0, 3.0, 20.0, -5.0, 8.0, 10.0));
        model.Recenter();

        HeadTrackingPose zeroed = model.Evaluate(10.1, CockpitHeadBox.TightFighter, true, true);
        Assert.True(zeroed.IsActive);
        Assert.Equal(0.0, zeroed.OffsetXM, 12);
        Assert.Equal(0.0, zeroed.OffsetYM, 12);
        Assert.Equal(0.0, zeroed.OffsetZM, 12);
        Assert.Equal(0.0, zeroed.YawRad, 12);
        Assert.Equal(0.0, zeroed.PitchRad, 12);
        Assert.Equal(0.0, zeroed.RollRad, 12);

        model.UpdateSample(new HeadTrackingRawSample(0.0, 2.0, -7.0, 35.0, 5.0, -2.0, 10.2));
        HeadTrackingPose shifted = model.Evaluate(10.3, CockpitHeadBox.TightFighter, true, true);
        Assert.True(shifted.IsActive);
        Assert.Equal(-0.05, shifted.OffsetXM, 12);
        Assert.Equal(0.04, shifted.OffsetYM, 12);
        Assert.Equal(-0.10, shifted.OffsetZM, 12);
        Assert.Equal(-15.0 * DeterministicMath.DegToRad, shifted.YawRad, 12);
        Assert.Equal(10.0 * DeterministicMath.DegToRad, shifted.PitchRad, 12);
        Assert.Equal(5.0 * DeterministicMath.DegToRad, shifted.RollRad, 12);

        // TogglePaused disables and resumes cleanly
        Assert.True(model.TogglePaused());
        Assert.True(model.IsPaused);
        Assert.False(model.Evaluate(10.4, CockpitHeadBox.TightFighter, true, true).IsActive);
        Assert.False(model.TogglePaused());
        Assert.True(model.Evaluate(10.5, CockpitHeadBox.TightFighter, true, true).IsActive);

        // Stale-signal timeout (> 1.5s) deactivates, fresh packet reactivates
        Assert.False(model.Evaluate(10.2 + HeadTrackingModel.DefaultTimeoutSeconds + 0.01, CockpitHeadBox.TightFighter, true, true).IsActive);
        model.UpdateSample(new HeadTrackingRawSample(5.0, -2.0, 3.0, 20.0, -5.0, 8.0, 12.5));
        Assert.True(model.Evaluate(12.6, CockpitHeadBox.TightFighter, true, true).IsActive);

        // Backwards timestamp resets zero reference
        model.UpdateSample(new HeadTrackingRawSample(-4.0, 0.0, 0.0, 10.0, 0.0, 0.0, 1.0));
        HeadTrackingPose afterReset = model.Evaluate(1.1, CockpitHeadBox.TightFighter, true, true);
        Assert.True(afterReset.IsActive);
        Assert.Equal(-0.04, afterReset.OffsetXM, 12);
        Assert.Equal(-10.0 * DeterministicMath.DegToRad, afterReset.YawRad, 12);
    }

    [Fact]
    public void UdpLoopbackPacket_RoundTripsThroughTryParseOpenTrackUdp()
    {
        using var receiver = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        int port = ((IPEndPoint)receiver.Client.LocalEndPoint!).Port;
        receiver.Client.ReceiveTimeout = 1000;

        byte[] datagram = new byte[HeadTrackingPacketParser.OpenTrackPacketBytes];
        WriteOpenTrackPacket(datagram, -12.0, 4.0, -10.0, 45.0, 10.0, 12.0);

        using var sender = new UdpClient();
        int sent = sender.Send(datagram, datagram.Length, new IPEndPoint(IPAddress.Loopback, port));
        Assert.Equal(48, sent);

        IPEndPoint? remote = null;
        byte[] received = receiver.Receive(ref remote);
        Assert.True(HeadTrackingPacketParser.TryParseOpenTrackUdp(received, 5.0, out HeadTrackingRawSample sample));
        Assert.Equal(-12.0, sample.XCm, 12);
        Assert.Equal(45.0, sample.YawDeg, 12);
        Assert.Equal(12.0, sample.RollDeg, 12);
    }

    [Fact]
    public void HotPathOperations_AllocateZeroBytes()
    {
        byte[] packet = new byte[HeadTrackingPacketParser.OpenTrackPacketBytes];
        WriteOpenTrackPacket(packet, -5.0, 2.0, -8.0, 30.0, 5.0, 4.0);
        var model = new HeadTrackingModel();
        CockpitHeadBox headBox = CockpitHeadBox.BubbleCanopyFighter;

        for (int i = 0; i < 64; i++)
        {
            HeadTrackingPacketParser.TryParseOpenTrackUdp(packet, 1.0 + i * 0.01, out HeadTrackingRawSample sample);
            model.UpdateSample(in sample);
            _ = model.Evaluate(1.0 + i * 0.01, in headBox, true, true);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                double t = 2.0 + i * 0.001;
                HeadTrackingPacketParser.TryParseOpenTrackUdp(packet, t, out HeadTrackingRawSample sample);
                model.UpdateSample(in sample);
                _ = model.Evaluate(t, in headBox, true, true);
            }
        });

        Assert.Equal(0, allocated);
    }
}
