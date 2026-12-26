using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>Bullet holes lie on the skin of the model and leave with the panel (spec 0121).</summary>
public sealed class SkinAnchorModelTests
{
    [Fact]
    public void Sample_PutsEveryHoleOnTheSkinWithItsNormalOutward()
    {
        SkinAnchorModel.SkinAnchor[] anchors = SkinAnchorModel.Sample(BoxAircraft());

        int side = 0, top = 0, bottom = 0;
        foreach (SkinAnchorModel.SkinAnchor a in anchors)
        {
            bool onSide = MathF.Abs(MathF.Abs(a.X) - 0.5f) < 1e-3f && a.NormalX * a.X > 0.0f && MathF.Abs(a.NormalX) > 0.99f;
            bool onTop = MathF.Abs(a.Y - 0.1f) < 1e-3f && a.NormalY > 0.99f && MathF.Abs(a.X) > 0.5f;
            bool onBottom = MathF.Abs(a.Y + 0.1f) < 1e-3f && a.NormalY < -0.99f && MathF.Abs(a.X) > 0.5f;
            Assert.True(onSide || onTop || onBottom, a.ToString());
            if (onSide) side++;
            if (onTop) top++;
            if (onBottom) bottom++;
        }

        Assert.True(side >= 8, $"{side} on the fuselage");
        Assert.True(top >= 12 && bottom >= 12, $"{top} above, {bottom} below the wing");
        Assert.True(anchors[0].Z < 0.0f, "the scorch mark needs a place at the front");
    }

    [Fact]
    public void Sample_GivesNothingForAnEmptyModel() => Assert.Empty(SkinAnchorModel.Sample([]));

    [Fact]
    public void IsPointDetached_FollowsTheCutsOfTheShader()
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", "yak1"));
        AirframeDamageVisualModel.FractureBounds b = AirframeDamageVisualModel.ComputeFractureBounds(d);
        uint outerLeft = 1u << (int)AirframePartId.WingOuterL;

        Assert.True(AirframeDamageVisualModel.IsPointDetached(-3.6f, -0.2f, 0.0f, outerLeft, in b));
        Assert.False(AirframeDamageVisualModel.IsPointDetached(-1.5f, -0.4f, 0.0f, outerLeft, in b));
        Assert.False(AirframeDamageVisualModel.IsPointDetached(3.6f, -0.2f, 0.0f, outerLeft, in b));
        Assert.True(AirframeDamageVisualModel.IsPointDetached(0.4f, 0.2f, 3.0f, 1u << (int)AirframePartId.FuselageRear, in b));
        Assert.False(AirframeDamageVisualModel.IsPointDetached(-3.6f, -0.2f, 0.0f, 0u, in b));
    }

    [Fact]
    public void FitStubToSkin_KeepsTheStubInsideTheCutSection()
    {
        // The stub starts too high and too thick; the wing box is y -0.1..0.1 and z -1..0.6.
        var stub = new AirframeDamageVisualModel.BreakStubSpec(
            AirframePartId.WingOuterR, new(2.5f, 0.2f, 0.0f), new(0.12f, 0.4f, 1.6f), true,
            AirframeDamageVisualModel.StubNormalAxis.PosX);

        AirframeDamageVisualModel.BreakStubSpec fitted = AirframeDamageVisualModel.FitStubToSkin(in stub, BoxAircraft());

        Assert.Equal(2.5f, fitted.CenterGodot.X, 3);
        Assert.Equal(0.0f, fitted.CenterGodot.Y, 3);
        Assert.Equal(-0.2f, fitted.CenterGodot.Z, 3);
        Assert.InRange(fitted.SizeGodot.Y, 0.15f, 0.2f);
        Assert.InRange(fitted.SizeGodot.Z, 0.8f, 1.6f);
        Assert.Equal(stub, AirframeDamageVisualModel.FitStubToSkin(in stub, []));
    }

    [Fact]
    public void FitStubToSkin_IgnoresAWireAboveTheBody()
    {
        // The wire is inside the reach of the stub and doubles the height of the section.
        var triangles = new List<float>(BoxAircraft());
        AddBox(triangles, -0.005f, 1.0f, -3.0f, 0.005f, 1.01f, 5.0f);
        var stub = new AirframeDamageVisualModel.BreakStubSpec(
            AirframePartId.FuselageRear, new(0.0f, 0.0f, 3.0f), new(1.4f, 1.6f, 0.18f), true,
            AirframeDamageVisualModel.StubNormalAxis.PosZ);

        AirframeDamageVisualModel.BreakStubSpec fitted = AirframeDamageVisualModel.FitStubToSkin(in stub, triangles.ToArray());

        Assert.InRange(fitted.SizeGodot.X, 0.8f, 1.0f);
        Assert.InRange(fitted.SizeGodot.Y, 0.7f, 1.0f);
        Assert.InRange(fitted.CenterGodot.Y + 0.5f * fitted.SizeGodot.Y, 0.3f, 0.5f);
    }

    /// <summary>A box fuselage 1 x 1 x 8 m and a box wing 10 x 0.2 x 1.6 m; -Z is forward.</summary>
    private static float[] BoxAircraft()
    {
        var t = new List<float>();
        AddBox(t, -0.5f, -0.5f, -3.0f, 0.5f, 0.5f, 5.0f);
        AddBox(t, -5.0f, -0.1f, -1.0f, 5.0f, 0.1f, 0.6f);
        return t.ToArray();
    }

    private static void AddBox(List<float> t, float x0, float y0, float z0, float x1, float y1, float z1)
    {
        Quad(t, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1));
        Quad(t, (x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0));
        Quad(t, (x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1));
        Quad(t, (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0));
        Quad(t, (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0));
        Quad(t, (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1));
    }

    private static void Quad(List<float> t, (float X, float Y, float Z) a, (float X, float Y, float Z) b,
        (float X, float Y, float Z) c, (float X, float Y, float Z) d)
    {
        foreach ((float X, float Y, float Z) v in new[] { a, b, c, a, c, d }) t.AddRange([v.X, v.Y, v.Z]);
    }
}
