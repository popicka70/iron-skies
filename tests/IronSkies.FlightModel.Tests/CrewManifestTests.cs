using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class CrewManifestTests
{
    private static string AircraftDir(string id) =>
        Path.Combine(AppContext.BaseDirectory, "aircraft", id);

    private static CrewManifest LoadAircraftManifest(string id, string? optionalCrewJson = null)
    {
        string dir = AircraftDir(id);
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(dir);
        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(dir);
        return CrewManifest.Build(id, bombing, gunners, optionalCrewJson);
    }

    [Fact]
    public void Spec0095Enums_MatchFrozenWireValues()
    {
        Assert.Equal((byte)0, (byte)CrewStationKind.Pilot);
        Assert.Equal((byte)1, (byte)CrewStationKind.Bombardier);
        Assert.Equal((byte)2, (byte)CrewStationKind.Gunner);
        Assert.Equal((byte)3, (byte)CrewStationKind.Observer);

        Assert.Equal((byte)0, (byte)GunFeedKind.Belt);
        Assert.Equal((byte)1, (byte)GunFeedKind.Drum);

        Assert.Equal((byte)0, (byte)GunSightKind.RingAndBead);
        Assert.Equal((byte)1, (byte)GunSightKind.SpiderSight);
        Assert.Equal((byte)2, (byte)GunSightKind.WeathervaneRing);
        Assert.Equal((byte)3, (byte)GunSightKind.IronPost);
        Assert.Equal((byte)4, (byte)GunSightKind.ReflectorFixed);
        Assert.Equal((byte)5, (byte)GunSightKind.ComputingGyro);

        Assert.Equal((byte)0, (byte)GunnerRoe.FireAtWill);
        Assert.Equal((byte)1, (byte)GunnerRoe.HoldFire);

        Assert.Equal((byte)0, (byte)GunnerRangeBand.Close);
        Assert.Equal((byte)1, (byte)GunnerRangeBand.Normal);
        Assert.Equal((byte)2, (byte)GunnerRangeBand.Long);
    }

    [Fact]
    public void Ar234B2_SingleSeatLean_IsStrictlyPilotOnly()
    {
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(AircraftDir("ar234-b2"));
        Assert.NotNull(bombing);
        Assert.Equal("single-seat-lean", bombing!.Station!.Posture);
        Assert.False(CrewManifest.HasDedicatedBombardierStation(bombing));

        CrewManifest manifest = LoadAircraftManifest("ar234-b2");
        Assert.Equal(1, manifest.StationCount);
        Assert.False(manifest.HasNonPilotStations);
        Assert.False(manifest.HasNonPilotBombardier);
        Assert.Equal(CrewStationKind.Pilot, manifest[0].Kind);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
    }

    [Theory]
    [InlineData("bf109-f2")]
    [InlineData("bf109-g6")]
    [InlineData("bf109-k4")]
    [InlineData("fw190-a8")]
    [InlineData("fw190-d9")]
    [InlineData("me163-b1a")]
    [InlineData("me262-a1a")]
    [InlineData("ho229-v3")]
    [InlineData("hurricane-mk2b")]
    [InlineData("yak1")]
    [InlineData("yak9")]
    [InlineData("spitfire-mk2a")]
    [InlineData("spitfire-mk9")]
    [InlineData("spitfire-mk14")]
    [InlineData("typhoon-1b")]
    [InlineData("tempest-v")]
    [InlineData("p38j")]
    [InlineData("p39q")]
    [InlineData("p47b")]
    [InlineData("p47d-25")]
    [InlineData("p51d-25")]
    [InlineData("yak3")]
    [InlineData("la7")]
    [InlineData("i16")]
    [InlineData("a6m2")]
    [InlineData("a6m5")]
    public void SingleSeatFighters_ArePilotOnlyWithNoPilotLeaveFlag(string aircraftId)
    {
        CrewManifest manifest = LoadAircraftManifest(aircraftId);
        Assert.Equal(1, manifest.StationCount);
        Assert.False(manifest.HasNonPilotStations);
        Assert.False(manifest.HasNonPilotBombardier);
        Assert.Equal("pilot", manifest[0].Id);
        Assert.Equal(CrewStationKind.Pilot, manifest[0].Kind);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
    }

    [Fact]
    public void Ju87d_ReflectorDive_HasPilotAndRearGunnerWithoutBombardier()
    {
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(AircraftDir("ju87d"));
        Assert.NotNull(bombing);
        Assert.Equal(BombsightKind.ReflectorDive, bombing!.Sight);
        Assert.False(CrewManifest.HasDedicatedBombardierStation(bombing));

        CrewManifest manifest = LoadAircraftManifest("ju87d");
        Assert.False(manifest.HasNonPilotBombardier);
        Assert.Equal(2, manifest.StationCount);
        Assert.Equal(1, manifest.GunnerStationCount);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
        Assert.True(manifest[1].RequiresLeavingPilotSeat);
        Assert.Equal(0, manifest[1].LinkedMountIndex);
    }

    [Fact]
    public void Po2_NightBomber_HasPilotAndRearShkasGunnerWithoutBombardier()
    {
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(AircraftDir("po2"));
        Assert.NotNull(bombing);
        Assert.False(CrewManifest.HasDedicatedBombardierStation(bombing));

        CrewManifest manifest = LoadAircraftManifest("po2");
        Assert.False(manifest.HasNonPilotBombardier);
        Assert.Equal(2, manifest.StationCount);
        Assert.Equal(1, manifest.GunnerStationCount);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
        Assert.True(manifest[1].RequiresLeavingPilotSeat);
        Assert.Equal(0, manifest[1].LinkedMountIndex);
    }

    [Fact]
    public void A20G_SolidNose_HasPilotAndTwoGunnersWithoutBombardier()
    {
        CrewManifest manifest = LoadAircraftManifest("a20g");
        Assert.False(manifest.HasNonPilotBombardier);
        Assert.Equal(3, manifest.StationCount);
        Assert.Equal(2, manifest.GunnerStationCount);
        Assert.False(manifest[0].RequiresLeavingPilotSeat);
        Assert.True(manifest[1].RequiresLeavingPilotSeat);
        Assert.True(manifest[2].RequiresLeavingPilotSeat);
        Assert.Equal(0, manifest[1].LinkedMountIndex);
        Assert.Equal(1, manifest[2].LinkedMountIndex);
    }

    [Theory]
    [InlineData("b17g", 9)]
    [InlineData("b24j", 6)]
    [InlineData("b25j", 5)]
    [InlineData("b26b", 5)]
    [InlineData("halifax-b3", 3)]
    [InlineData("he111-h16", 5)]
    [InlineData("ju52-3m", 1)]
    [InlineData("ju88-a4", 4)]
    [InlineData("lancaster-b1", 3)]
    [InlineData("wellington-bx", 2)]
    [InlineData("il4", 3)]
    public void DedicatedBombardierBombers_IncludeBombardierAndAllGunMounts(string aircraftId, int expectedGunMounts)
    {
        CrewManifest manifest = LoadAircraftManifest(aircraftId);
        Assert.True(manifest.HasNonPilotBombardier);
        Assert.Equal(1, manifest.BombardierStationIndex);
        Assert.Equal(expectedGunMounts, manifest.GunnerStationCount);
        Assert.Equal(2 + expectedGunMounts, manifest.StationCount);

        Assert.False(manifest[0].RequiresLeavingPilotSeat);
        Assert.Equal(CrewStationKind.Bombardier, manifest[1].Kind);
        Assert.True(manifest[1].RequiresLeavingPilotSeat);
        Assert.Equal(-1, manifest[1].LinkedMountIndex);

        for (int i = 0; i < expectedGunMounts; i++)
        {
            CrewStationDefinition s = manifest[2 + i];
            Assert.Equal(CrewStationKind.Gunner, s.Kind);
            Assert.True(s.RequiresLeavingPilotSeat);
            Assert.Equal(i, s.LinkedMountIndex);
            Assert.True(s.PlanformNormPos.IsInUnitSquare);
            Assert.False(string.IsNullOrWhiteSpace(s.DisplayNameKey));
        }
    }

    [Fact]
    public void OptionalCrewJson_DerivesObserverStationsForMosquitoC47AndBf110()
    {
        const string mosquitoCrew = """
        {
          "observers": [
            {
              "id": "navigator",
              "crewMemberId": "navigator",
              "displayNameKey": "crew.station.navigator",
              "planformNormPos": [0.56, 0.34],
              "eyeBody": [0.79, 0.258, -0.835],
              "usesSharedCockpit": true
            }
          ]
        }
        """;
        CrewManifest mosquito = LoadAircraftManifest("mosquito-fb6", mosquitoCrew);
        Assert.Equal(2, mosquito.StationCount);
        Assert.Equal(1, mosquito.ObserverStationCount);
        Assert.False(mosquito.HasNonPilotBombardier);
        Assert.Equal(CrewStationKind.Observer, mosquito[1].Kind);
        Assert.True(mosquito[1].RequiresLeavingPilotSeat);
        Assert.True(mosquito[1].UsesSharedCockpit);
        Assert.Equal("crew.station.navigator", mosquito[1].DisplayNameKey);

        const string c47Crew = """
        {
          "stations": [
            { "id": "copilot", "kind": "observer", "crewMemberId": "copilot", "planformNormPos": [0.56, 0.13], "usesSharedCockpit": true },
            { "id": "navigator_astrodome", "kind": "observer", "crewMemberId": "navigator", "planformNormPos": [0.50, 0.21] }
          ]
        }
        """;
        CrewManifest c47 = LoadAircraftManifest("c47", c47Crew);
        Assert.Equal(3, c47.StationCount);
        Assert.Equal(2, c47.ObserverStationCount);
        Assert.Equal(CrewStationKind.Observer, c47[1].Kind);
        Assert.Equal(CrewStationKind.Observer, c47[2].Kind);
        Assert.True(c47[1].RequiresLeavingPilotSeat);
        Assert.True(c47[2].RequiresLeavingPilotSeat);

        const string bf110Crew = """
        {
          "stations": [
            { "id": "radar_op", "kind": "observer", "crewMemberId": "crew_radar_op", "planformNormPos": [0.50, 0.32] }
          ]
        }
        """;
        CrewManifest bf110 = LoadAircraftManifest("bf110-g4", bf110Crew);
        Assert.Equal(3, bf110.StationCount);
        Assert.Equal(1, bf110.GunnerStationCount);
        Assert.Equal(1, bf110.ObserverStationCount);
        Assert.Equal("rear", bf110[1].Id);
        Assert.Equal("radar_op", bf110[2].Id);
        Assert.Equal(CrewStationKind.Observer, bf110[2].Kind);
    }

    [Fact]
    public void OnDiskCrewJson_LoadsObserverStationsForMosquitoC47AndBf110()
    {
        CrewManifest LoadFromDisk(string id)
        {
            string dir = AircraftDir(id);
            BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(dir);
            GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(dir);
            return CrewManifest.LoadFromDirectory(dir, id, bombing, gunners);
        }

        // Spec 0108 / ADR-0059: Mosquito FB Mk VI shared-cockpit navigator observer.
        CrewManifest mosquito = LoadFromDisk("mosquito-fb6");
        Assert.Equal(2, mosquito.StationCount);
        Assert.Equal(0, mosquito.GunnerStationCount);
        Assert.Equal(1, mosquito.ObserverStationCount);
        Assert.False(mosquito.HasNonPilotBombardier);
        Assert.Equal("navigator", mosquito[1].Id);
        Assert.Equal(CrewStationKind.Observer, mosquito[1].Kind);
        Assert.True(mosquito[1].RequiresLeavingPilotSeat);
        Assert.True(mosquito[1].UsesSharedCockpit);
        Assert.NotNull(mosquito[1].EyeBody);

        // Spec 0108 / ADR-0059: C-47A shared-cockpit co-pilot + dedicated astrodome navigator.
        CrewManifest c47 = LoadFromDisk("c47");
        Assert.Equal(3, c47.StationCount);
        Assert.Equal(0, c47.GunnerStationCount);
        Assert.Equal(2, c47.ObserverStationCount);
        Assert.False(c47.HasNonPilotBombardier);
        Assert.Equal("copilot", c47[1].Id);
        Assert.Equal(CrewStationKind.Observer, c47[1].Kind);
        Assert.True(c47[1].RequiresLeavingPilotSeat);
        Assert.True(c47[1].UsesSharedCockpit);
        Assert.Equal("navigator_astrodome", c47[2].Id);
        Assert.Equal(CrewStationKind.Observer, c47[2].Kind);
        Assert.True(c47[2].RequiresLeavingPilotSeat);
        Assert.False(c47[2].UsesSharedCockpit);
        Assert.NotNull(c47[2].EyeBody);

        // Spec 0106 / ADR-0057: Bf 110 G-4/R6 rear MG 81Z gunner + FuG 220b radar_op observer.
        CrewManifest bf110 = LoadFromDisk("bf110-g4");
        Assert.Equal(3, bf110.StationCount);
        Assert.Equal(1, bf110.GunnerStationCount);
        Assert.Equal(1, bf110.ObserverStationCount);
        Assert.False(bf110.HasNonPilotBombardier);
        Assert.Equal("rear", bf110[1].Id);
        Assert.Equal(CrewStationKind.Gunner, bf110[1].Kind);
        Assert.Equal("radar_op", bf110[2].Id);
        Assert.Equal(CrewStationKind.Observer, bf110[2].Kind);
        Assert.True(bf110[2].RequiresLeavingPilotSeat);
        Assert.False(bf110[2].UsesSharedCockpit);
        Assert.NotNull(bf110[2].EyeBody);

        // Spec 0108 / ADR-0059: Ar 234 B-2 remains strictly pilot-only on disk.
        CrewManifest ar234 = LoadFromDisk("ar234-b2");
        Assert.Equal(1, ar234.StationCount);
        Assert.False(ar234.HasNonPilotStations);
        Assert.False(ar234.HasNonPilotBombardier);

        // Every one of the 15 multi-crew aircraft ships a valid on-disk crew.json manifest.
        string[] allFifteen =
        {
            "b17g", "b24j", "b25j", "b26b", "a20g",
            "lancaster-b1", "halifax-b3", "wellington-bx",
            "he111-h16", "ju88-a4", "bf110-g4", "ju52-3m",
            "mosquito-fb6", "c47", "il2m3",
        };
        foreach (string id in allFifteen)
        {
            Assert.True(File.Exists(Path.Combine(AircraftDir(id), "crew.json")), $"{id}: missing on-disk crew.json");
            CrewManifest m = LoadFromDisk(id);
            Assert.True(m.StationCount >= 2, $"{id}: expected >=2 stations, got {m.StationCount}");
            Assert.Equal("pilot", m[0].Id);
            Assert.False(m[0].RequiresLeavingPilotSeat);
            for (int i = 1; i < m.StationCount; i++)
            {
                Assert.True(m[i].RequiresLeavingPilotSeat, $"{id}/{m[i].Id}: must require leaving pilot seat");
                Assert.True(m[i].PlanformNormPos.IsInUnitSquare, $"{id}/{m[i].Id}: planformNormPos out of unit square");
            }
        }
    }

    [Fact]
    public void DualRoleCrewMemberId_KillingCrewmanLocksOutAllLinkedStations()
    {
        const string b17CrewOverrides = """
        {
          "stations": [
            { "id": "bombardier", "kind": "bombardier", "crewMemberId": "bombardier" },
            { "id": "chin", "kind": "gunner", "crewMemberId": "bombardier" },
            { "id": "cheek_r", "kind": "gunner", "crewMemberId": "bombardier" }
          ]
        }
        """;
        CrewManifest manifest = LoadAircraftManifest("b17g", b17CrewOverrides);
        int bombIdx = manifest.FindStationIndex("bombardier");
        int chinIdx = manifest.FindStationIndex("chin");
        int cheekRIdx = manifest.FindStationIndex("cheek_r");
        int tailIdx = manifest.FindStationIndex("tail");

        Assert.Equal(manifest[bombIdx].CrewMemberIndex, manifest[chinIdx].CrewMemberIndex);
        Assert.Equal(manifest[bombIdx].CrewMemberIndex, manifest[cheekRIdx].CrewMemberIndex);
        Assert.NotEqual(manifest[bombIdx].CrewMemberIndex, manifest[tailIdx].CrewMemberIndex);

        ulong allAlive = manifest.AllCrewAliveMask;
        Assert.True(manifest.IsStationAvailable(bombIdx, allAlive));
        Assert.True(manifest.IsStationAvailable(chinIdx, allAlive));
        Assert.True(manifest.IsStationAvailable(cheekRIdx, allAlive));

        ulong afterBombardierKilled = manifest.ClearCrewMember(allAlive, "bombardier");
        Assert.False(manifest.IsStationAvailable(bombIdx, afterBombardierKilled));
        Assert.False(manifest.IsStationAvailable(chinIdx, afterBombardierKilled));
        Assert.False(manifest.IsStationAvailable(cheekRIdx, afterBombardierKilled));
        Assert.True(manifest.IsStationAvailable(tailIdx, afterBombardierKilled));
        Assert.True(manifest.IsStationAvailable(0, afterBombardierKilled));

        int nextGunner = manifest.NextAvailableStation(bombIdx, afterBombardierKilled, CrewStationKind.Gunner);
        Assert.NotEqual(chinIdx, nextGunner);
        Assert.NotEqual(cheekRIdx, nextGunner);
        Assert.True(manifest.IsStationAvailable(nextGunner, afterBombardierKilled));
    }

    [Fact]
    public void ManifestQueries_AllocateZeroBytes()
    {
        GunMountDefinition[] mounts = GunnerLoader.LoadFromDirectory(AircraftDir("b17g"));
        CrewManifest manifest = LoadAircraftManifest("b17g");
        var gunner = new GunnerSystem(mounts, 1234UL);

        // Warm up JIT.
        ulong mask = manifest.BuildCrewAliveMask(gunner);
        _ = manifest.IsStationAvailable(1, mask);
        _ = manifest.FindStationIndex("tail");
        _ = manifest.NextAvailableStation(0, mask, CrewStationKind.Gunner);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                ulong m = manifest.BuildCrewAliveMask(gunner);
                bool avail = manifest.IsStationAvailable(2, m);
                int idx = manifest.FindStationByMountIndex(0);
                int next = manifest.NextAvailableStation(idx, m, CrewStationKind.Gunner);
                if (!avail || next < 0)
                {
                    throw new InvalidOperationException("Unexpected unavailable station.");
                }
            }
        });

        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void OnDiskCrewJson_LoadsFourStationsForTu2s()
    {
        string dir = AircraftDir("tu2");
        BombingSpec? bombing = BombingSpecLoader.LoadFromDirectory(dir);
        GunMountDefinition[] gunners = GunnerLoader.LoadFromDirectory(dir);
        CrewManifest tu2 = CrewManifest.LoadFromDirectory(dir, "tu2", bombing, gunners);

        Assert.Equal(4, tu2.StationCount);
        Assert.Equal(3, tu2.GunnerStationCount);
        Assert.Equal(0, tu2.ObserverStationCount);
        Assert.False(tu2.HasNonPilotBombardier);
        Assert.Equal("dorsal_fwd", tu2[1].Id);
        Assert.Equal("dorsal_aft", tu2[2].Id);
        Assert.Equal("ventral", tu2[3].Id);
        Assert.Equal(CrewStationKind.Gunner, tu2[1].Kind);
        Assert.Equal(CrewStationKind.Gunner, tu2[2].Kind);
        Assert.Equal(CrewStationKind.Gunner, tu2[3].Kind);
    }
}
