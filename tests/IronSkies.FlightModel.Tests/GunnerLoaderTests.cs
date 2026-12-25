using IronSkies.FlightModel.Combat;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0011 S2 goal 1: the per-aircraft gun mounts (<c>gunners.json</c>) load and
/// validate in the engine-free core. Every mount, gun and arc is cited in the file; these
/// tests pin the roster so a data edit that drops a mount or a gun fails loudly. An absent
/// file means no gunners (the pre-S2 path is byte-identical).
/// </summary>
public sealed class GunnerLoaderTests
{
    private static GunMountDefinition[] Load(string id) =>
        GunnerLoader.LoadFromDirectory(
            Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    private static GunMountDefinition Get(GunMountDefinition[] mounts, string name) =>
        mounts.First(m => m.Name == name);

    [Fact]
    public void AbsentFile_MeansNoGunners()
    {
        // The Spitfire has no gunners.json (fixed guns only).
        GunMountDefinition[] mounts = Load("spitfire-mk9");
        Assert.Empty(mounts);
    }

    [Fact]
    public void B17G_LoadsEveryMountWithTheThirteen50s()
    {
        GunMountDefinition[] mounts = Load("b17g");
        string[] required =
        {
            "chin", "cheek_l", "cheek_r", "top", "ball",
            "waist_l", "waist_r", "tail", "radio",
        };
        foreach (string name in required)
        {
            Assert.Contains(mounts, m => m.Name == name);
        }

        // 2 chin + 1 + 1 cheek + 2 top + 2 ball + 1 + 1 waist + 2 tail + 1 radio = 13.
        int guns = 0;
        foreach (GunMountDefinition m in mounts)
        {
            guns += m.GunCount;
        }

        Assert.Equal(13, guns);
        Assert.All(mounts, m => Assert.Equal(".50 M2", m.Gun.Name));
    }

    [Fact]
    public void B24J_LoadsFourTwinTurretsAndTwoSingleWaistGuns()
    {
        GunMountDefinition[] mounts = Load("b24j");
        Assert.Equal(6, mounts.Length);
        foreach (string station in new[] { "nose", "top", "ball", "tail" })
            Assert.Equal(2, Get(mounts, station).GunCount);
        foreach (string station in new[] { "waist_l", "waist_r" })
            Assert.Equal(1, Get(mounts, station).GunCount);
    }

    [Fact]
    public void Lancaster_LoadsThreeFnTurretsWithEight303s()
    {
        GunMountDefinition[] mounts = Load("lancaster-b1");
        Assert.Equal(3, mounts.Length);
        Assert.Equal(2, Get(mounts, "nose").GunCount);
        Assert.Equal(2, Get(mounts, "mid_upper").GunCount);
        Assert.Equal(4, Get(mounts, "tail").GunCount);
        Assert.All(mounts, m => Assert.Equal(".303 Browning", m.Gun.Name));
    }

    [Fact]
    public void B26B_LoadsDorsalTailWaistAndNose()
    {
        GunMountDefinition[] mounts = Load("b26b");
        foreach (string name in new[] { "top", "tail", "waist_l", "waist_r", "nose" })
        {
            Assert.Contains(mounts, m => m.Name == name);
        }
    }

    [Fact]
    public void B25J_LoadsDorsalTailWaistAndNose()
    {
        GunMountDefinition[] mounts = Load("b25j");
        foreach (string name in new[] { "top", "tail", "waist_l", "waist_r", "nose" })
        {
            Assert.Contains(mounts, m => m.Name == name);
        }
    }

    [Fact]
    public void Ju88_LoadsNoseDorsalAndVentral()
    {
        // ADR-0056 / Spec 0105: D.(Luft) T. 2088 A-4 100% MG 81J/MG 81Z fit across 4 Staende.
        GunMountDefinition[] mounts = Load("ju88-a4");
        Assert.Equal(4, mounts.Length);
        Assert.Equal("MG 81J", Get(mounts, "nose").Gun.Name);
        Assert.Equal(1, Get(mounts, "nose").GunCount);
        Assert.Equal("MG 81J", Get(mounts, "dorsal_l").Gun.Name);
        Assert.Equal(1, Get(mounts, "dorsal_l").GunCount);
        Assert.Equal("MG 81J", Get(mounts, "dorsal_r").Gun.Name);
        Assert.Equal(1, Get(mounts, "dorsal_r").GunCount);
        Assert.Equal("MG 81Z", Get(mounts, "ventral").Gun.Name);
        Assert.Equal(2, Get(mounts, "ventral").GunCount);
    }

    [Fact]
    public void He111_LoadsNoseDorsalVentralAndWaist()
    {
        // ADR-0055 / Spec 0104: L.Dv.T. 2111 H-16/Wa production armament across A/B/C/D-Staende.
        GunMountDefinition[] mounts = Load("he111-h16");
        Assert.Equal(5, mounts.Length);
        Assert.Equal("MG FF/M", Get(mounts, "nose").Gun.Name);
        Assert.Equal(1, Get(mounts, "nose").GunCount);
        Assert.Equal("MG 131", Get(mounts, "dorsal").Gun.Name);
        Assert.Equal(1, Get(mounts, "dorsal").GunCount);
        Assert.Equal("MG 81Z", Get(mounts, "ventral").Gun.Name);
        Assert.Equal(2, Get(mounts, "ventral").GunCount);
        Assert.Equal("MG 81", Get(mounts, "waist_l").Gun.Name);
        Assert.Equal(1, Get(mounts, "waist_l").GunCount);
        Assert.Equal("MG 81", Get(mounts, "waist_r").Gun.Name);
        Assert.Equal(1, Get(mounts, "waist_r").GunCount);
    }

    [Fact]
    public void EveryMount_HasACitedSourceAndValidArc()
    {
        foreach (string id in new[] { "b17g", "lancaster-b1", "b26b", "b25j", "ju88-a4", "he111-h16", "wellington-bx" })
        {
            foreach (GunMountDefinition m in Load(id))
            {
                Assert.False(string.IsNullOrWhiteSpace(m.Source), $"{id}/{m.Name} has no source");
                Assert.True(m.Gun.MuzzleVelocityMs > 0.0, $"{id}/{m.Name} muzzle velocity");
                Assert.True(m.Gun.RoundsPerMinute > 0.0, $"{id}/{m.Name} rpm");
                Assert.True(m.Gun.ProjectileMassKg > 0.0, $"{id}/{m.Name} projectile mass");
                Assert.True(m.AzimuthMinDeg < m.AzimuthMaxDeg || m.AzimuthMinDeg > m.AzimuthMaxDeg,
                    $"{id}/{m.Name} azimuth arc is empty");
                Assert.True(m.ElevationMinDeg < m.ElevationMaxDeg, $"{id}/{m.Name} elevation arc is empty");
            }
        }
    }

    [Fact]
    public void Parse_RejectsDuplicateMountAndMissingGun()
    {
        Assert.Throws<InvalidDataException>(() => GunnerLoader.Parse(
            "{\"mounts\":[{\"name\":\"a\",\"pivot\":[0,0,0],\"gun\":{\"name\":\"x\",\"ammo\":1,\"damage\":1},\"crew\":[0,0,0]},{\"name\":\"a\",\"pivot\":[0,0,0],\"gun\":{\"name\":\"x\",\"ammo\":1,\"damage\":1},\"crew\":[0,0,0]}]}"));
        Assert.Throws<InvalidDataException>(() => GunnerLoader.Parse(
            "{\"mounts\":[{\"name\":\"a\",\"pivot\":[0,0,0],\"crew\":[0,0,0]}]}"));
    }
}