using System.Collections.Generic;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class ForestSpeciesCatalogTests
{
    [Fact]
    public void AllElevenSpeciesHaveValidProfilesAndVariants()
    {
        Assert.Equal(15, ForestSpeciesCatalog.TotalSpeciesCount);
        Assert.Equal(10, ForestSpeciesCatalog.ForestSpeciesCount);
        Assert.Equal(3, ForestSpeciesCatalog.CrownVariantCount);

        var ids = new HashSet<string>();
        for (int i = 0; i < ForestSpeciesCatalog.TotalSpeciesCount; i++)
        {
            ref readonly ForestSpeciesProfile p = ref ForestSpeciesCatalog.GetProfile(i);
            Assert.Equal(i, p.Index);
            Assert.True(ids.Add(p.Id), $"Duplicate species id {p.Id}");
            if (!ForestSpeciesCatalog.IsTropicalSpecies(i))
            {
                Assert.NotEqual(p.IsDeciduous, p.IsConifer);
                Assert.InRange(p.CrownWidthMeters, 3.5, 18.0);
                Assert.InRange(p.TrunkFraction, 0.10, 0.55);
            }
            else
            {
                Assert.False(p.IsDeciduous);
                Assert.False(p.IsConifer);
                Assert.InRange(p.CrownWidthMeters, 8.0, 24.0);
                Assert.InRange(p.TrunkFraction, 0.15, 0.85);
            }
            Assert.InRange(p.HeightMeters, 8.0, 40.0);
            Assert.InRange(ForestSpeciesCatalog.EncodeShaderHeight(p.HeightMeters), 0.05, 1.0);
        }

        Assert.True(ForestSpeciesCatalog.IsDeciduous(ForestSpeciesCatalog.Elm));
        Assert.True(ForestSpeciesCatalog.IsDeciduous(ForestSpeciesCatalog.Ash));
        Assert.True(ForestSpeciesCatalog.IsDeciduous(ForestSpeciesCatalog.Lime));
        Assert.True(ForestSpeciesCatalog.IsDeciduous(ForestSpeciesCatalog.OrchardApple));
        Assert.True(ForestSpeciesCatalog.IsConifer(ForestSpeciesCatalog.Spruce));
        Assert.True(ForestSpeciesCatalog.IsConifer(ForestSpeciesCatalog.ScotsPine));
        Assert.True(ForestSpeciesCatalog.IsConifer(ForestSpeciesCatalog.SilverFir));
    }

    [Fact]
    public void RegionalMixProducesAuthenticEnglandNormandyAndAlpsSpecies()
    {
        // Kent, Southern England (51.2 N, 0.75 E)
        Assert.Equal(ForestRegion.England, ForestSpeciesCatalog.ClassifyRegion(0.75, 51.2, 80.0));
        // Normandy bocage (49.08 N, -0.95 E)
        Assert.Equal(ForestRegion.Normandy, ForestSpeciesCatalog.ClassifyRegion(-0.95, 49.08, 120.0));
        // Tyrol valley (47.26 N, 11.32 E, 700 m)
        Assert.Equal(ForestRegion.Alps, ForestSpeciesCatalog.ClassifyRegion(11.32, 47.26, 700.0));

        var englandSeen = new HashSet<int>();
        var normandyHedgeSeen = new HashSet<int>();
        var alpsSeen = new HashSet<int>();
        for (uint h = 0; h < 200; h++)
        {
            englandSeen.Add(ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.Oak, 0.75, 51.2, 80.0, h * 37u, false));
            normandyHedgeSeen.Add(ForestSpeciesCatalog.ResolveHedgerowTreeSpecies(-0.95, 49.08, 120.0, h * 53u));
            alpsSeen.Add(ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.Beech, 11.32, 47.26, 850.0, h * 41u, false));
        }

        Assert.Contains(ForestSpeciesCatalog.Elm, englandSeen);
        Assert.Contains(ForestSpeciesCatalog.Oak, englandSeen);
        Assert.Contains(ForestSpeciesCatalog.Ash, englandSeen);
        Assert.Contains(ForestSpeciesCatalog.Elm, normandyHedgeSeen);
        Assert.Contains(ForestSpeciesCatalog.OrchardApple, normandyHedgeSeen);
        Assert.DoesNotContain(ForestSpeciesCatalog.OrchardApple, alpsSeen);
        Assert.Contains(ForestSpeciesCatalog.Beech, alpsSeen);
    }

    [Fact]
    public void ConiferBaseSpeciesAlwaysStayConifer()
    {
        for (uint h = 0; h < 64; h++)
        {
            Assert.Equal(ForestSpeciesCatalog.Spruce,
                ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.Spruce, 0.75, 51.2, 80.0, h, false));
            Assert.Equal(ForestSpeciesCatalog.ScotsPine,
                ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.ScotsPine, -0.95, 49.08, 120.0, h, false));
            Assert.Equal(ForestSpeciesCatalog.SilverFir,
                ForestSpeciesCatalog.ResolveRegionalSpecies(ForestSpeciesCatalog.SilverFir, 11.32, 47.26, 900.0, h, false));
        }
    }
}
