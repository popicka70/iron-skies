using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class WheelContactShadowModelTests
{
    [Fact]
    public void GroundedMainWheelProducesCrispOpaqueShadowThatFadesOnLiftoff()
    {
        WheelFootprint fp = WheelContactShadowModel.DeriveWheelFootprint(0.24f, 0.66f, isSecondaryWheel: false);
        ContactShadowSample grounded = WheelContactShadowModel.ComputeWheelShadow(0.0f, 1.0f, fp);
        ContactShadowSample lowHover = WheelContactShadowModel.ComputeWheelShadow(0.75f, 1.0f, fp);
        ContactShadowSample airborne = WheelContactShadowModel.ComputeWheelShadow(2.4f, 1.0f, fp);

        Assert.True(grounded.Visible);
        Assert.InRange(grounded.Opacity, 0.85f, 0.96f);
        Assert.True(lowHover.Visible);
        Assert.True(lowHover.Opacity < grounded.Opacity * 0.45f);
        Assert.True(lowHover.WidthMeters > grounded.WidthMeters); // penumbra spreads with height
        Assert.False(airborne.Visible);
        Assert.Equal(0.0f, airborne.Opacity);
    }

    [Fact]
    public void RetractedGearSuppressesBothWheelAndBellyShadows()
    {
        WheelFootprint fp = WheelContactShadowModel.DeriveWheelFootprint(0.24f, 0.66f, isSecondaryWheel: false);
        ContactShadowSample wheel = WheelContactShadowModel.ComputeWheelShadow(0.0f, 0.25f, fp);
        ContactShadowSample belly = WheelContactShadowModel.ComputeBellyAoShadow(1.0f, 0.25f, 11.2f, 9.1f);

        Assert.False(wheel.Visible);
        Assert.False(belly.Visible);
    }

    [Fact]
    public void HeavyBomberFootprintScalesLargerThanFighter()
    {
        WheelFootprint fighterMain = WheelContactShadowModel.DeriveWheelFootprint(0.22f, 0.64f, false);
        WheelFootprint bomberMain = WheelContactShadowModel.DeriveWheelFootprint(0.55f, 1.40f, false);
        WheelFootprint fighterTail = WheelContactShadowModel.DeriveWheelFootprint(0.12f, 0.24f, true);

        Assert.True(bomberMain.BaseWidthMeters > fighterMain.BaseWidthMeters);
        Assert.True(bomberMain.BaseLengthMeters > fighterMain.BaseLengthMeters);
        Assert.True(fighterMain.BaseLengthMeters > fighterTail.BaseLengthMeters);

        ContactShadowSample fighterBelly = WheelContactShadowModel.ComputeBellyAoShadow(1.2f, 1.0f, 11.2f, 9.1f);
        ContactShadowSample bomberBelly = WheelContactShadowModel.ComputeBellyAoShadow(2.0f, 1.0f, 31.6f, 22.7f);
        Assert.True(fighterBelly.Visible && bomberBelly.Visible);
        Assert.True(bomberBelly.WidthMeters > fighterBelly.WidthMeters * 2.0f);
    }
}
