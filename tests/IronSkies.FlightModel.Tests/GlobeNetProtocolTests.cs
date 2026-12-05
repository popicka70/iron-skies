using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class GlobeNetProtocolTests
{
    [Fact]
    public void ReanchoredDeltaKeepsInheritedEcefPositionsAndRebasesCombat()
    {
        Vec3 anchor = GlobeNetProtocol.QuantizePosition(new Vec3(4_182_804.38, 12_345.12, 4_796_815.77));
        Vec3 remote = anchor + new Vec3(400, -1.5, 3350);
        NetSnapshot Snapshot(uint tick, Vec3 origin) => new()
        {
            Tick = tick, Anchor = origin, SelfId = 1,
            Players =
            [
                new() { PlayerId = 1, Position = origin, Orientation = new Quat(0.5, 0.5, -0.5, 0.5) },
                new() { PlayerId = 2, Position = remote },
            ],
        };
        var old = Snapshot(1, anchor);
        byte[] keyframe = GlobeNetProtocol.Encode(old, null, []);
        Assert.True(GlobeNetProtocol.TryUnwrap(keyframe, out byte[] inner));
        Assert.True(NetProtocol.TryDecodeSnapshot(inner, out NetSnapshot decoded));
        Assert.Equal(anchor, decoded.Anchor);
        Assert.Equal(remote, decoded.Players[1].Position);

        Vec3 next = anchor + new Vec3(3800, 0.5, 40);
        NetGlobeEntity[] combat = [new(NetGlobeEntityKind.Round, 2, remote, new Vec3(875, -65, 12))];
        byte[] delta = GlobeNetProtocol.Encode(Snapshot(2, next), old, combat);
        Assert.True(GlobeNetProtocol.TryUnwrap(delta, out inner));
        Assert.True(NetProtocol.TryDecodeSnapshotDelta(inner, decoded, out NetSnapshot current));
        Assert.Equal(next, current.Players[0].Position);
        Assert.Equal(remote, current.Players[1].Position);
        Assert.Equal(combat, GlobeNetProtocol.ReadEntities(delta, inner.Length, current.Anchor));
        Assert.False(GlobeNetProtocol.TryUnwrap(delta[..^1], out _));
        delta[1]++;
        Assert.False(GlobeNetProtocol.TryUnwrap(delta, out _));
    }
}
