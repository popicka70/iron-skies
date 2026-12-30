using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Regression and zero-allocation coverage for online multiplayer performance fixes:
/// target lifecycle removal, gunner ground-bounds + Isa.Density parity, WGS84 convex-ellipsoid
/// TryGroundContact early-out parity, zero-alloc gunner/globe-entity wire helpers, and idle-to-active
/// bomber swarm task re-arming.
/// </summary>
public sealed class OnlinePerfAndBallisticsTests
{
    private const double Dt = 1.0 / 240.0;

    private static readonly GlobeDatum Datum = new(File.ReadAllBytes(
        Path.Combine(AppContext.BaseDirectory, "geodesy", "egm2008-europe.gz")));

    private static string RepoRoot() =>
        Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", ".."));

    private static OperationDefinition LoadShippedOp(string slug) =>
        OperationDefinition.Parse(File.ReadAllText(
            Path.Combine(RepoRoot(), "game", "assets", "online_operations", $"{slug}.json")));

    private sealed class CountingGeodeticHillGround(double hillPeakM, double upperBoundM)
        : IGroundSurface, IGroundSurfaceBounds, IGeodeticHeightBounds
    {
        public int ExactCalls { get; private set; }

        public double HeightAt(double eastMeters, double northMeters)
        {
            ExactCalls++;
            return eastMeters > 600.0 ? hillPeakM : 20.0;
        }

        public double UpperBoundHeightAt(double eastMeters, double northMeters) => upperBoundM;

        public double ComputeNeighborhoodMslUpperBound(double latitudeRad, double longitudeRad) => upperBoundM;
    }

    private sealed class PlainHillGround(double hillPeakM) : IGroundSurface
    {
        public double HeightAt(double eastMeters, double northMeters) =>
            eastMeters > 600.0 ? hillPeakM : 20.0;
    }

    private static GunMountDefinition TestForwardTurret() => new()
    {
        Name = "Nose",
        PivotBody = new Vec3(4.0, 0.0, 0.0),
        Gun = new WeaponDefinition
        {
            Name = ".50 M2",
            MuzzleVelocityMs = 850.0,
            RoundsPerMinute = 900.0,
            Ammo = 200,
            Damage = 10.0,
            DispersionRad = 0.002,
            ProjectileMassKg = 0.046,
            DragFactorM2PerKg = 0.0014,
        },
        GunCount = 1,
        AzimuthMinDeg = -60.0,
        AzimuthMaxDeg = 60.0,
        ElevationMinDeg = -45.0,
        ElevationMaxDeg = 45.0,
        TraverseRateDegPerSec = 90.0,
        ElevationRateDegPerSec = 90.0,
        Powered = true,
        CrewStationBody = Vec3.Zero,
        Occlusion = Array.Empty<OcclusionCone>(),
        Source = "unit test",
    };

    [Fact]
    public void RemoveTarget_RemovesDespawnedTargetsFromWeaponsStoresGunnersAndSimulator()
    {
        AircraftDefinition def = AircraftLoader.LoadFromDirectory(
            Path.Combine(RepoRoot(), "game", "assets", "aircraft", "spitfire-mk9"));
        var state = AircraftState.CreateAirborne(def, 1500.0, 120.0, 0.0);
        var sim = new AircraftSimulator(def, state, FlatGround.Instance, 123UL);
        var gunner = new GunnerSystem([TestForwardTurret()], 456UL);

        var t1 = new DamageTarget { Position = new Vec3(0, 100, 1500), Radius = 8.0, MaxHealth = 100.0, Health = 100.0 };
        var t2 = new DamageTarget { Position = new Vec3(0, 200, 1500), Radius = 8.0, MaxHealth = 100.0, Health = 100.0 };

        sim.AddTarget(t1);
        sim.AddTarget(t2);
        gunner.AddTarget(t1);
        gunner.AddTarget(t2);
        Assert.Equal(2, sim.Weapons.Targets.Count);

        sim.RemoveTarget(t1);
        Assert.True(gunner.RemoveTarget(t1));
        Assert.False(gunner.RemoveTarget(t1));
        Assert.Single(sim.Weapons.Targets);
        Assert.Same(t2, sim.Weapons.Targets[0]);

        sim.RemoveTarget(t2);
        Assert.True(gunner.RemoveTarget(t2));
        Assert.Empty(sim.Weapons.Targets);
    }

    [Fact]
    public void GunnerSystem_GroundSurfaceBoundsSkipsHighAltitudeQueriesWithExactImpactParity()
    {
        GunMountDefinition mount = TestForwardTurret();
        var plainGunner = new GunnerSystem([mount], 77UL);
        var boundedGunner = new GunnerSystem([mount], 77UL);

        // Place an enemy forward and slightly below so the nose turret fires downward toward the hill.
        var targetPos = new Vec3(260.0, 0.0, 290.0);
        var targetPlain = new DamageTarget { Position = targetPos, Radius = 1.0, MaxHealth = 1e6, Health = 1e6 };
        var targetBounded = new DamageTarget { Position = targetPos, Radius = 1.0, MaxHealth = 1e6, Health = 1e6 };
        plainGunner.AddTarget(targetPlain);
        boundedGunner.AddTarget(targetBounded);

        var plain = new PlainHillGround(hillPeakM: 180.0);
        var bounded = new CountingGeodeticHillGround(hillPeakM: 180.0, upperBoundM: 220.0);

        var bomberPos = new Vec3(0.0, 0.0, 420.0);
        var bomberVel = new Vec3(80.0, 0.0, 0.0);
        for (int i = 0; i < 600; i++)
        {
            plainGunner.Step(Quat.Identity, bomberPos, bomberVel, plain, Dt);
            boundedGunner.Step(Quat.Identity, bomberPos, bomberVel, bounded, Dt);
        }

        Assert.Equal(plainGunner.ImpactEventTotal, boundedGunner.ImpactEventTotal);
        Assert.True(plainGunner.ImpactEventTotal > 0, "Expected gunner rounds to impact ground.");
        for (int i = 0; i < plainGunner.ImpactEventCount; i++)
        {
            ProjectileImpactEvent a = plainGunner.ImpactEventAt(i);
            ProjectileImpactEvent b = boundedGunner.ImpactEventAt(i);
            Assert.Equal(a.Kind, b.Kind);
            Assert.Equal(a.Position, b.Position);
        }

        Assert.True(bounded.ExactCalls < 4000, $"Expected bounded ground to skip high ticks, got {bounded.ExactCalls}.");
    }

    [Fact]
    public void GlobeContactSurface_TryGroundContactAndConvexUpperBound_MatchAtEcefWithZeroHighCalls()
    {
        var origin = new TerrainOrigin { Easting = 691506.364, Northing = 5455241.9 };
        var detailed = new CountingGeodeticHillGround(hillPeakM: 180.0, upperBoundM: 250.0);
        var coarse = new PlainHillGround(hillPeakM: 180.0);
        var gated = new AltitudeGatedGroundSurface(coarse, detailed, detailThresholdAglMeters: 400.0);
        var surface = new GlobeContactSurface(origin.Easting, origin.Northing, gated, Datum);

        // Anchor at 3,500 m MSL over Normandy.
        GlobeGeodesy.Geodetic anchorMsl = GlobeGeodesy.Unproject(origin.Easting + 700.0, origin.Northing + 5900.0, 3500.0);
        GlobeGeodesy.Geodetic anchorEll = Datum.ToEllipsoidal(anchorMsl);
        GlobeGeodesy.Frame axes = GlobeGeodesy.Tangent(anchorEll, GlobeGeodesy.Project(anchorEll).Convergence);
        double localUpper = surface.ComputeLocalEllipsoidalUpperBound(anchorEll, out double safeRadiusMeters);
        Assert.True(double.IsFinite(localUpper) && localUpper > 300.0 && localUpper < 500.0, $"localUpper={localUpper}");
        Assert.True(safeRadiusMeters >= 10_000.0, $"safeRadiusMeters={safeRadiusMeters}");

        // 1. Convex-ellipsoid tangent check: a bullet 5 km away at 3,300 m MSL stays strictly above localUpper.
        Vec3 highPoint = axes.ToEcef(new Vec3(5000.0, 1000.0, -200.0));
        double minEllipsoidalH = anchorEll.Height + (highPoint - axes.Origin).Dot(axes.Up);
        Assert.True(minEllipsoidalH > localUpper, $"minEllipsoidalH={minEllipsoidalH} localUpper={localUpper}");
        Assert.False(surface.TryGroundContact(highPoint, out _));
        Assert.Equal(0, detailed.ExactCalls);

        // 2. Mid-altitude bullet above coarse+400 m: AltitudeGatedGroundSurface early-outs without touching detailed.
        GlobeGeodesy.Geodetic midMsl = GlobeGeodesy.Unproject(origin.Easting + 750.0, origin.Northing + 5950.0, 700.0);
        Vec3 midPoint = GlobeGeodesy.ToEcef(Datum.ToEllipsoidal(midMsl));
        Assert.False(surface.TryGroundContact(midPoint, out _));
        Assert.Equal(0, detailed.ExactCalls);

        // 3. Underground point at -5 m MSL: returns true with bit-identical contact point vs AtEcef.
        GlobeGeodesy.Geodetic lowMsl = GlobeGeodesy.Unproject(origin.Easting + 750.0, origin.Northing + 5950.0, -5.0);
        Vec3 lowPoint = GlobeGeodesy.ToEcef(Datum.ToEllipsoidal(lowMsl));
        bool fastLow = surface.TryGroundContact(lowPoint, out Vec3 fastContact);
        GroundContact exactLow = surface.AtEcef(lowPoint);
        Assert.True(fastLow);
        Assert.True(exactLow.DepthAt(lowPoint) >= 0);
        Assert.Equal(exactLow.Point, fastContact);

        // 4. FlatGround yields tight ~150 m upper bound; arbitrary unbounded surface yields +Inf.
        var flatSurface = new GlobeContactSurface(origin.Easting, origin.Northing, FlatGround.Instance, Datum);
        Assert.InRange(flatSurface.ComputeLocalEllipsoidalUpperBound(anchorEll, out double flatSafeRadius), 120.0, 200.0);
        Assert.True(flatSafeRadius >= 50_000.0);
        var unboundedSurface = new GlobeContactSurface(origin.Easting, origin.Northing, coarse, Datum);
        Assert.True(double.IsPositiveInfinity(unboundedSurface.ComputeLocalEllipsoidalUpperBound(anchorEll, out _)));

        // 5. TryGroundContact allocates 0 bytes in steady state.
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                surface.TryGroundContact(midPoint, out _);
            }
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void EncodeGunnerFireInto_AndReadEntitiesInto_MatchAllocatingVariantsAtZeroBytes()
    {
        var legacyFire = new NetGunnerFire
        {
            ShooterId = 7,
            MountIndex = 2,
            MuzzlePosition = new Vec3(4000000.5, 500000.25, 4900000.75),
            Direction = new Vec3(0.0, 1.0, 0.0),
        };
        var extFire = new NetGunnerFire
        {
            ShooterId = 65,
            MountIndex = 4,
            MuzzlePosition = new Vec3(4000123.5, 500456.25, 4900789.75),
            Direction = new Vec3(0.6, 0.8, 0.0),
            CaliberMm = 12.7f,
            TracerColor = TracerColorKind.RedHeadlight,
        };

        byte[] legacyRef = NetProtocol.EncodeGunnerFire(legacyFire);
        byte[] extRef = NetProtocol.EncodeGunnerFire(extFire);
        byte[] legacyBuf = new byte[NetProtocol.GunnerFireLegacyByteLength];
        byte[] extBuf = new byte[NetProtocol.GunnerFireExtendedByteLength];

        Assert.Equal(legacyRef.Length, NetProtocol.EncodeGunnerFireInto(in legacyFire, legacyBuf));
        Assert.Equal(legacyRef, legacyBuf);
        Assert.Equal(extRef.Length, NetProtocol.EncodeGunnerFireInto(in extFire, extBuf));
        Assert.Equal(extRef, extBuf);

        long fireAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                NetProtocol.EncodeGunnerFireInto(in extFire, extBuf);
            }
        });
        Assert.Equal(0L, fireAlloc);

        var snap = new NetSnapshot
        {
            Tick = 42,
            SelfId = 1,
            Anchor = new Vec3(4000000.0, 500000.0, 4900000.0),
            Players = [new NetPlayerState { PlayerId = 1, Position = new Vec3(4000000.0, 500000.0, 4900000.0), Orientation = Quat.Identity }],
        };
        NetGlobeEntity[] entities =
        [
            new(NetGlobeEntityKind.Store, 2, snap.Anchor + new Vec3(10.0, 20.0, -5.0), new Vec3(50.0, 0.0, -10.0)),
            new(NetGlobeEntityKind.Round, 3, snap.Anchor + new Vec3(-15.0, 5.0, 2.0), new Vec3(700.0, 10.0, 0.0)),
        ];
        byte[] wire = GlobeNetProtocol.Encode(snap, null, entities);
        Assert.True(GlobeNetProtocol.TryUnwrap(wire, out byte[] inner));
        NetGlobeEntity[] expected = GlobeNetProtocol.ReadEntities(wire, inner.Length, snap.Anchor);
        var reused = new List<NetGlobeEntity>(8);

        int count = GlobeNetProtocol.ReadEntitiesInto(wire, inner.Length, snap.Anchor, reused);
        Assert.Equal(expected.Length, count);
        Assert.Equal(expected, reused.ToArray());

        long readAlloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                GlobeNetProtocol.ReadEntitiesInto(wire, inner.Length, snap.Anchor, reused);
            }
        });
        Assert.Equal(0L, readAlloc);
    }

    [Fact]
    public void OnlineTaskGenerator_RequeueActiveAirTaskSpawns_RestoresBomberSwarmAfterIdleShed()
    {
        OperationDefinition op = LoadShippedOp("ruhr-bomber-swarm-defense-1945");
        var gen = new OnlineTaskGenerator(op);
        var scratch = new OnlineTaskSpawnRequest[32];

        // Initial seed produces 2 bomber waves (maxConcurrentBomberWaves=2).
        int initialCount = gen.DrainSpawnRequests(scratch);
        int initialBombers = 0;
        for (int i = 0; i < initialCount; i++)
        {
            if (scratch[i].SpawnKind == OnlineTaskSpawnKind.BomberRaid) initialBombers++;
        }
        Assert.Equal(2, initialBombers);

        // Simulate idle shedding: queue is empty, but the bomber tasks are still active.
        Assert.Equal(0, gen.DrainSpawnRequests(scratch));

        int requeued = gen.RequeueActiveAirTaskSpawns();
        Assert.True(requeued >= 2, $"Expected >= 2 active air tasks requeued, got {requeued}.");

        // Calling a second time while queued must deduplicate (0 extra entries).
        Assert.Equal(0, gen.RequeueActiveAirTaskSpawns());

        int drainedAgain = gen.DrainSpawnRequests(scratch);
        int requeuedBombers = 0;
        for (int i = 0; i < drainedAgain; i++)
        {
            if (scratch[i].SpawnKind == OnlineTaskSpawnKind.BomberRaid) requeuedBombers++;
        }
        Assert.Equal(2, requeuedBombers);

        // Zero heap allocations in steady state.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            gen.RequeueActiveAirTaskSpawns();
            gen.DrainSpawnRequests(scratch);
        });
        Assert.Equal(0L, alloc);
    }
}
