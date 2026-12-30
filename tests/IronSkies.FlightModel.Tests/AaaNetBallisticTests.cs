using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Verification for Spec 0164 multiplayer wire parity (<c>TypeAaaBallisticEvent = 58</c>),
/// <c>&lt;= 20 km</c> interest culling, <c>&lt;= 2.5 KB/s</c> Channel 3 bandwidth budget,
/// zero-alloc codecs, and live searchlight beam extinguishment on unit destruction.
/// </summary>
public sealed class AaaNetBallisticTests
{
    private static string CombatAssetDir()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !Directory.Exists(Path.Combine(dir.FullName, "game", "assets", "combat")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "game", "assets", "combat");
    }

    [Fact]
    public void Type58_RoundTripsAllSixSubKinds_WithExactSizesAndZeroAlloc()
    {
        AaaBallisticNetEvent[] samples =
        [
            new(AaaBallisticEventSubKind.MuzzleHeavy, false, AaaFaction.Axis, 2, false, 1003, 4, 0x2A,
                new Vec3(12345.5, -8421.25, 42.75), new Vec3(410.5, -280.25, 620.0)),
            new(AaaBallisticEventSubKind.MuzzleLightTracer, false, AaaFaction.Allied, 1, false, 20012, 2, 0x7F,
                new Vec3(-4200.0, 9100.75, 118.25), new Vec3(-520.0, 440.5, 480.25)),
            new(AaaBallisticEventSubKind.AirburstHeavy, true, AaaFaction.Axis, 3, true, 1003, 5, 0x91,
                new Vec3(15400.25, -6200.5, 6480.0), Vec3.Zero),
            new(AaaBallisticEventSubKind.SelfDestructLight, false, AaaFaction.Allied, 0, false, 20012, 1, 0x44,
                new Vec3(-3100.5, 9800.25, 1850.5), Vec3.Zero),
            new(AaaBallisticEventSubKind.SearchlightBeam, false, AaaFaction.Axis, 0, true, 1003, 6, 0x11,
                new Vec3(12300.0, -8400.0, 40.0), new Vec3(0.32, -0.45, 0.83372657)),
            new(AaaBallisticEventSubKind.CookOff, false, AaaFaction.Axis, 2, false, 1003, 4, 0xEE,
                new Vec3(12345.5, -8421.25, 42.75), Vec3.Zero),
        ];

        Span<byte> buf = stackalloc byte[AaaNetProtocolBallistic.KinematicEventPacketSize];
        for (int i = 0; i < samples.Length; i++)
        {
            AaaBallisticNetEvent src = samples[i];
            int len = AaaNetProtocolBallistic.Encode(in src, buf);
            int expectedLen = AaaNetProtocolBallistic.HasVectorPayload(src.SubKind) ? 24 : 18;
            Assert.Equal(expectedLen, len);
            Assert.Equal(AaaNetProtocolBallistic.TypeAaaBallisticEvent, buf[0]);

            Assert.True(AaaNetProtocolBallistic.TryDecode(buf[..len], out AaaBallisticNetEvent dst));
            Assert.Equal(src.SubKind, dst.SubKind);
            Assert.Equal(src.IsEcef, dst.IsEcef);
            Assert.Equal(src.Faction, dst.Faction);
            Assert.Equal(src.CaliberCode, dst.CaliberCode);
            Assert.Equal(src.AuxFlag, dst.AuxFlag);
            Assert.Equal(src.SiteId, dst.SiteId);
            Assert.Equal(src.UnitIndex, dst.UnitIndex);
            Assert.Equal(src.Seed, dst.Seed);
            Assert.True((dst.Position - src.Position).Length <= 0.25);

            if (src.SubKind == AaaBallisticEventSubKind.SearchlightBeam)
            {
                double dot = src.Vector.NormalizedOrZero().Dot(dst.Vector.NormalizedOrZero());
                Assert.True(dot > 0.99999, $"Searchlight beam direction drifted (dot={dot:F6}).");
            }
            else if (AaaNetProtocolBallistic.HasVectorPayload(src.SubKind))
            {
                Assert.True((dst.Vector - src.Vector).Length <= 0.15);
            }
            else
            {
                Assert.Equal(Vec3.Zero, dst.Vector);
            }
        }

        // Strict zero-allocation wire codec proof.
        byte[] heapBuf = new byte[AaaNetProtocolBallistic.KinematicEventPacketSize];
        AaaBallisticNetEvent sample = samples[1];
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1_000; i++)
            {
                int n = AaaNetProtocolBallistic.Encode(in sample, heapBuf);
                AaaNetProtocolBallistic.TryDecode(heapBuf.AsSpan(0, n), out _);
            }
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void Type58_InterestCullingAndBandwidthStayWithinBudgetInHeavyCombat()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 1500,
            Slug = "mp-heavy-battery",
            Name = "MP Heavy + Light Battery",
            Theatre = "normandy-1944",
            Faction = AaaFaction.Axis,
            ZoneKind = AaaSiteZoneKind.Land,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg-riese", OffsetEastM = -40, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "kommandogeraet-40", OffsetEastM = 0, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = 20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = 30, OffsetNorthM = -20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = 20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-88-36", OffsetEastM = -30, OffsetNorthM = -20 },
                new AaaSiteUnitPlacement { EquipmentId = "flak-37mm", OffsetEastM = 60, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flakvierling-20mm", OffsetEastM = -60, OffsetNorthM = 0 },
            ],
        };

        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 777UL, missionDate: new MissionDate(1944, 6, 20));
        Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
        Span<byte> wireBuf = stackalloc byte[AaaNetProtocolBallistic.KinematicEventPacketSize];

        long nearPeerBytes = 0;
        long farPeerBytes = 0;
        int muzzleHeavy = 0;
        int airburstHeavy = 0;
        int muzzleLight = 0;

        const double dt = 0.1;
        const double totalSec = 35.0;
        int steps = (int)(totalSec / dt);
        for (int s = 0; s < steps; s++)
        {
            double t = s * dt;
            // High bomber + low strafer simultaneously engage both heavy and light guns.
            ReadOnlySpan<AaaAircraftTarget> targets =
            [
                new(1u, new Vec3(-2200.0 + t * 105.0, 1200.0, 5600.0), new Vec3(105.0, 0.0, 0.0), AaaFaction.Allied, WingspanM: 31.6, IsMultiEngine: true),
                new(2u, new Vec3(-1200.0 + t * 70.0, 350.0, 320.0), new Vec3(70.0, 0.0, 0.0), AaaFaction.Allied, WingspanM: 11.2),
            ];
            model.Step(dt, targets, sunElevationDeg: 25.0, cloudSight: null, windVelocity: new Vec3(4.0, 2.0, 0.0));
            int n = model.DrainFireEvents(fires);
            for (int i = 0; i < n; i++)
            {
                AaaBallisticNetEvent evt = AaaNetProtocolBallistic.FromFireRecord(in fires[i]);
                int len = AaaNetProtocolBallistic.Encode(in evt, wireBuf);
                if (evt.SubKind == AaaBallisticEventSubKind.MuzzleHeavy) muzzleHeavy++;
                else if (evt.SubKind == AaaBallisticEventSubKind.AirburstHeavy) airburstHeavy++;
                else if (evt.SubKind == AaaBallisticEventSubKind.MuzzleLightTracer) muzzleLight++;

                if (AaaNetProtocolBallistic.IsWithinInterestRadius(evt.Position, peerEastM: 2_000.0, peerNorthM: 1_000.0))
                {
                    nearPeerBytes += len;
                }
                if (AaaNetProtocolBallistic.IsWithinInterestRadius(evt.Position, peerEastM: 28_000.0, peerNorthM: 0.0))
                {
                    farPeerBytes += len;
                }
            }
        }

        double nearBytesPerSec = nearPeerBytes / totalSec;
        Assert.True(muzzleHeavy > 0 && airburstHeavy > 0 && muzzleLight > 0,
            $"Expected heavy muzzle ({muzzleHeavy}), heavy airburst ({airburstHeavy}), and light tracer ({muzzleLight}) events.");
        Assert.Equal(0L, farPeerBytes);
        Assert.True(nearBytesPerSec <= AaaNetProtocolBallistic.MaxBytesPerSecondPerClient,
            $"Near-peer Channel 3 AAA bandwidth was {nearBytesPerSec:F1} B/s (limit <= 2500 B/s).");
    }

    [Fact]
    public void SearchlightDestruction_ExtinguishesExactBeamImmediately()
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(CombatAssetDir());
        AaaSiteSpec site = new()
        {
            Id = 1501,
            Slug = "night-searchlight-test",
            Name = "Night Searchlight Site",
            Theatre = "normandy-1944",
            Faction = AaaFaction.Axis,
            SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "flakscheinwerfer-150", OffsetEastM = -50, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = "flakscheinwerfer-150", OffsetEastM = 50, OffsetNorthM = 0 },
            ],
        };

        var model = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 55UL);
        Span<AaaSearchlightBeamInfo> beams = stackalloc AaaSearchlightBeamInfo[8];

        // Daytime (+20 deg): strictly 0 active searchlight beams.
        Assert.Equal(0, model.CopyActiveSearchlightBeams(20.0, 0.0, 0.0, 10_000.0, beams));

        // Night (-15 deg): both surviving lamps produce live beams.
        int nightCount = model.CopyActiveSearchlightBeams(-15.0, 0.0, 0.0, 10_000.0, beams);
        Assert.Equal(2, nightCount);

        // Destroy lamp 0 -> lamp 0's beam extinguishes immediately while lamp 1 remains lit.
        Assert.True(model.ApplyUnitDamage(1501, 0, 1000.0, 20.0, 20.0, isDirectHit: true, out AaaUnitState st));
        Assert.Equal(AaaUnitState.Destroyed, st);

        int afterKill = model.CopyActiveSearchlightBeams(-15.0, 0.0, 0.0, 10_000.0, beams);
        Assert.Equal(1, afterKill);
        Assert.Equal((byte)1, beams[0].UnitIndex);
    }
}
