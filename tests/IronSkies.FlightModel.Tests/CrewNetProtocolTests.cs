using System.Buffers.Binary;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class CrewNetProtocolTests
{
    [Fact]
    public void WireConstants_MatchSpec0095Contract()
    {
        Assert.Equal((byte)41, CrewNetProtocol.TypeInputGunner);
        Assert.True(CrewNetProtocol.PacketSize <= 12, $"Packet size {CrewNetProtocol.PacketSize} must be <= 12 B.");
        Assert.Equal(11, CrewNetProtocol.PacketSize);
    }

    [Theory]
    [InlineData(0U, (byte)0, 0.0, 0.0, false, false, GunnerRoe.FireAtWill, GunnerRangeBand.Close, false)]
    [InlineData(42U, (byte)7, -140.25, 34.75, true, false, GunnerRoe.FireAtWill, GunnerRangeBand.Normal, true)]
    [InlineData(999_999U, (byte)8, 179.99, -89.50, true, true, GunnerRoe.HoldFire, GunnerRangeBand.Long, true)]
    [InlineData(uint.MaxValue, CrewNetProtocol.NoStation, -180.0, 90.0, false, true, GunnerRoe.HoldFire, GunnerRangeBand.Close, false)]
    public void RoundTrip_PreservesAllFieldsWithinQuantizationPrecision(
        uint seq,
        byte stationIdx,
        double azDeg,
        double elDeg,
        bool trigger,
        bool reload,
        GunnerRoe roe,
        GunnerRangeBand band,
        bool ads)
    {
        var input = new GunnerInputFrame(seq, stationIdx, azDeg, elDeg, trigger, reload, roe, band, ads);
        Span<byte> buf = stackalloc byte[CrewNetProtocol.PacketSize];

        int written = CrewNetProtocol.Encode(in input, buf);
        Assert.Equal(CrewNetProtocol.PacketSize, written);
        Assert.Equal(CrewNetProtocol.TypeInputGunner, buf[0]);

        Assert.True(CrewNetProtocol.TryDecode(buf, out GunnerInputFrame decoded));
        Assert.Equal(seq, decoded.Sequence);
        Assert.Equal(stationIdx, decoded.StationIdx);
        Assert.InRange(decoded.AzimuthDeg - azDeg, -0.011, 0.011);
        Assert.InRange(decoded.ElevationDeg - elDeg, -0.011, 0.011);
        Assert.Equal(trigger, decoded.Trigger);
        Assert.Equal(reload, decoded.Reload);
        Assert.Equal(roe, decoded.Roe);
        Assert.Equal(band, decoded.RangeBand);
        Assert.Equal(ads, decoded.Ads);
    }

    [Fact]
    public void Quantization_WrapsAzimuthClampsElevationAndGuardsNonFinite()
    {
        Assert.Equal(-14000, CrewNetProtocol.QuantizeAzimuthDeg(220.0));
        Assert.Equal(-140.0, CrewNetProtocol.DequantizeAzimuthDeg(-14000), 6);
        Assert.Equal(9000, CrewNetProtocol.QuantizeElevationDeg(135.0));
        Assert.Equal(-9000, CrewNetProtocol.QuantizeElevationDeg(-120.0));
        Assert.Equal(0, CrewNetProtocol.QuantizeAzimuthDeg(double.NaN));
        Assert.Equal(0, CrewNetProtocol.QuantizeElevationDeg(double.PositiveInfinity));
    }

    [Fact]
    public void TryDecode_RejectsMalformedLengthTypeRangeBandAndAngles()
    {
        var valid = new GunnerInputFrame(1U, 2, 10.0, -5.0, true, false, GunnerRoe.FireAtWill, GunnerRangeBand.Normal, false);
        byte[] packet = CrewNetProtocol.EncodeToArray(in valid);

        // Wrong length
        Assert.False(CrewNetProtocol.TryDecode(packet.AsSpan(0, CrewNetProtocol.PacketSize - 1), out _));
        Assert.False(CrewNetProtocol.TryDecode(new byte[CrewNetProtocol.PacketSize + 1], out _));

        // Wrong type byte (e.g. colliding with RailNetProtocol 31 or Hazard 40)
        byte[] badType = (byte[])packet.Clone();
        badType[0] = 31;
        Assert.False(CrewNetProtocol.TryDecode(badType, out _));

        // Invalid range band value (3)
        byte[] badBand = (byte[])packet.Clone();
        badBand[6] |= (3 << 4);
        Assert.False(CrewNetProtocol.TryDecode(badBand, out _));

        // Out-of-range raw azimuth (+18001)
        byte[] badAz = (byte[])packet.Clone();
        BinaryPrimitives.WriteInt16LittleEndian(badAz.AsSpan(2, 2), 18001);
        Assert.False(CrewNetProtocol.TryDecode(badAz, out _));

        // Out-of-range raw elevation (-9001)
        byte[] badEl = (byte[])packet.Clone();
        BinaryPrimitives.WriteInt16LittleEndian(badEl.AsSpan(4, 2), -9001);
        Assert.False(CrewNetProtocol.TryDecode(badEl, out _));
    }

    [Fact]
    public void EncodeAndTryDecode_AllocateZeroBytes()
    {
        var frame = new GunnerInputFrame(123U, 3, -135.5, 22.25, true, false, GunnerRoe.FireAtWill, GunnerRangeBand.Long, true);
        Span<byte> buf = stackalloc byte[CrewNetProtocol.PacketSize];

        // Warm up JIT.
        CrewNetProtocol.Encode(in frame, buf);
        CrewNetProtocol.TryDecode(buf, out _);

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10_000; i++)
        {
            CrewNetProtocol.Encode(in frame, buf);
            if (!CrewNetProtocol.TryDecode(buf, out GunnerInputFrame decoded) || decoded.StationIdx != 3)
            {
                throw new InvalidOperationException();
            }
        }

        long allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        Assert.Equal(0L, allocated);
    }
}
