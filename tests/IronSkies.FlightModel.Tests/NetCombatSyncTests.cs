using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class NetCombatSyncTests
{
    [Fact]
    public void SnapshotAndDelta_RoundTripWeaponsFiringBit_AtZeroExtraBytes()
    {
        NetSnapshot MakeSnapshot(uint tick, bool p1Firing, bool p2Firing) => new()
        {
            Tick = tick,
            SelfId = 1,
            Anchor = new Vec3(0, 0, 1500),
            Players =
            [
                new NetPlayerState
                {
                    PlayerId = 1,
                    AircraftType = 0,
                    Health = 1000.0,
                    Position = new Vec3(0, 0, 1500),
                    Orientation = Quat.Identity,
                    Velocity = new Vec3(0, 120, 0),
                    Rpm = 2400,
                    WeaponsFiring = p1Firing,
                },
                new NetPlayerState
                {
                    PlayerId = 2,
                    AircraftType = 1,
                    Health = 950.0,
                    Position = new Vec3(120, 200, 1520),
                    Orientation = Quat.FromHeading(0.5),
                    Rpm = 2200,
                    WeaponsFiring = p2Firing,
                },
            ],
        };

        NetSnapshot idleSnap = MakeSnapshot(10, false, false);
        NetSnapshot firingSnap = MakeSnapshot(10, false, true);

        byte[] idleBytes = NetProtocol.EncodeSnapshot(idleSnap);
        byte[] firingBytes = NetProtocol.EncodeSnapshot(firingSnap);
        // Zero extra bytes on the wire when firing!
        Assert.Equal(idleBytes.Length, firingBytes.Length);

        Assert.True(NetProtocol.TryDecodeSnapshot(firingBytes, out NetSnapshot decodedFull));
        Assert.Equal(1, decodedFull.Players[0].PlayerId);
        Assert.False(decodedFull.Players[0].WeaponsFiring);
        Assert.Equal(2, decodedFull.Players[1].PlayerId);
        Assert.True(decodedFull.Players[1].WeaponsFiring);

        // Delta snapshot round-trips firing bit on-off-on at 0 extra bytes.
        NetSnapshot nextIdle = MakeSnapshot(11, false, false);
        NetSnapshot nextFiring = MakeSnapshot(11, true, true);
        byte[] deltaIdle = NetProtocol.EncodeSnapshotDelta(nextIdle, idleSnap);
        byte[] deltaFiring = NetProtocol.EncodeSnapshotDelta(nextFiring, idleSnap);
        Assert.Equal(deltaIdle.Length, deltaFiring.Length);

        Assert.True(NetProtocol.TryDecodeSnapshotDelta(deltaFiring, idleSnap, out NetSnapshot decodedDelta));
        Assert.True(decodedDelta.Players[0].WeaponsFiring);
        Assert.True(decodedDelta.Players[1].WeaponsFiring);

        // Globe wrapper round-trips firing bit identically with zero Round entities.
        byte[] globeBytes = GlobeNetProtocol.Encode(firingSnap, null, []);
        Assert.True(GlobeNetProtocol.TryUnwrap(globeBytes, out byte[] inner));
        Assert.True(NetProtocol.TryDecodeSnapshot(inner, out NetSnapshot decodedGlobe));
        Assert.True(decodedGlobe.Players[1].WeaponsFiring);
        Assert.Empty(GlobeNetProtocol.ReadEntities(globeBytes, inner.Length, decodedGlobe.Anchor));
    }

    [Fact]
    public void GunnerFire_RoundTripsLegacy51BAndExtended54BWithBallistics()
    {
        var legacy = new NetGunnerFire
        {
            ShooterId = 2,
            MountIndex = 4,
            MuzzlePosition = new Vec3(10.0, 20.0, 1500.0),
            Direction = new Vec3(0.0, -1.0, 0.0),
        };
        byte[] legacyBytes = NetProtocol.EncodeGunnerFire(legacy);
        Assert.Equal(51, legacyBytes.Length);
        Assert.True(NetProtocol.TryDecodeGunnerFire(legacyBytes, out NetGunnerFire decodedLegacy));
        Assert.Equal(0.0f, decodedLegacy.CaliberMm);
        Assert.Equal(TracerColorKind.None, decodedLegacy.TracerColor);

        var extended = new NetGunnerFire
        {
            ShooterId = 2,
            MountIndex = 4,
            MuzzlePosition = new Vec3(10.5, 20.25, 1500.75),
            Direction = new Vec3(0.6, 0.8, 0.0),
            CaliberMm = 12.7f,
            TracerColor = TracerColorKind.RedHeadlight,
        };
        byte[] extBytes = NetProtocol.EncodeGunnerFire(extended);
        Assert.Equal(54, extBytes.Length);
        Assert.True(NetProtocol.TryDecodeGunnerFire(extBytes, out NetGunnerFire decodedExt));
        Assert.Equal(2, decodedExt.ShooterId);
        Assert.Equal(4, decodedExt.MountIndex);
        Assert.Equal(12.7f, decodedExt.CaliberMm, precision: 1);
        Assert.Equal(TracerColorKind.RedHeadlight, decodedExt.TracerColor);
        Assert.Equal(extended.MuzzlePosition, decodedExt.MuzzlePosition);
        Assert.Equal(extended.Direction, decodedExt.Direction);
    }
}
