using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class AirframeDamageNetProtocolTests
{
    [Fact]
    public void AirframeDamageWireFrame_IsUnder45Bytes_AndRoundTripsLosslessly()
    {
        var serverState = new AirframeDamageState(engineCount: 4);
        var rng = new DeterministicRandom(42UL);
        serverState.DamagePart(AirframePartId.Engine1, 0.45);
        serverState.DamageEngineFluid(1, coolantLeakRate: 0.25, oilLeakRate: 0.15);
        serverState.PunctureTank(2, holeAreaCm2: 9.0, selfSealing: false, incendiary: true, ref rng);
        serverState.IgniteZone(2, 0.8);
        serverState.IgniteEngine(1, 0.65);
        serverState.FailEquipment(
            EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Hydraulics | EquipmentFailureFlags.GunsLeft);
        serverState.JamPart(AirframePartId.AileronR, 0.4);
        serverState.DetachPart(AirframePartId.WingOuterL);
        serverState.SetOverstress(0.75);

        NetProtocol.NetAirframeDamage tx = NetProtocol.NetAirframeDamage.PopulateFrom(7, serverState);
        byte[] packet = NetProtocol.EncodeAirframeDamage(tx);

        Assert.Equal(44, packet.Length);
        Assert.True(packet.Length <= 45);
        Assert.Equal(NetProtocol.TypeAirframeDamage, packet[0]);

        Assert.True(NetProtocol.TryDecodeAirframeDamage(packet, out NetProtocol.NetAirframeDamage rx));
        Assert.Equal(7, rx.PlayerId);
        Assert.Equal(serverState.Revision, rx.Revision);
        Assert.Equal(serverState.DetachedMask, rx.DetachedMask);
        Assert.Equal(serverState.JammedMask, rx.JammedMask);
        Assert.Equal(serverState.FreeFloatingMask, rx.FreeFloatingMask);
        Assert.Equal(serverState.BurningMask, rx.BurningMask);
        Assert.Equal((ushort)serverState.EquipmentFailures, rx.EquipmentFailureMask);

        var clientState = new AirframeDamageState(engineCount: 4);
        rx.ApplyTo(clientState);

        Assert.True(clientState.IsDetached(AirframePartId.WingOuterL));
        Assert.True(clientState.IsDetached(AirframePartId.AileronL));
        Assert.True(clientState.IsJammed(AirframePartId.AileronR));
        Assert.Equal(serverState.BurningMask, clientState.BurningMask);
        Assert.True((clientState.BurningMask & (1u << (3 + 1))) != 0u);
        Assert.True((clientState.BurningMask & (1u << (8 + 2))) != 0u);
        Assert.True(clientState.EngineFireIntensity(1) >= 0.5);
        Assert.Equal(serverState.EquipmentFailures, clientState.EquipmentFailures);
        Assert.True(clientState.IsEquipmentFailed(EquipmentFailureFlags.Electrical));
        Assert.True(clientState.IsEquipmentFailed(EquipmentFailureFlags.Hydraulics));
        Assert.True(clientState.IsEquipmentFailed(EquipmentFailureFlags.GunsLeft));
        Assert.InRange(clientState.GetIntegrity(AirframePartId.Engine1), 0.48, 0.62);
        Assert.InRange(clientState.OverstressFraction, 0.70, 0.80);
    }

    [Fact]
    public void AirframeDamageWireFrame_ZeroAllocSpanCodec_RejectsCorruptLengthOrType()
    {
        var serverState = new AirframeDamageState(1);
        serverState.DamagePart(AirframePartId.Fin, 0.5);

        var tx = NetProtocol.NetAirframeDamage.PopulateFrom(3, serverState);
        Span<byte> buf = stackalloc byte[NetProtocol.AirframeDamageSize];
        NetProtocol.EncodeAirframeDamage(tx, buf);

        var rx = new NetProtocol.NetAirframeDamage();
        Assert.True(NetProtocol.TryDecodeAirframeDamage(buf, rx));
        Assert.Equal(3, rx.PlayerId);

        buf[0] = NetProtocol.TypeSessionTime;
        Assert.False(NetProtocol.TryDecodeAirframeDamage(buf, rx));
        Assert.False(NetProtocol.TryDecodeAirframeDamage(buf[..10], rx));
    }
}
