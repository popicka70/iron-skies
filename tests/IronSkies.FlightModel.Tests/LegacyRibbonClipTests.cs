using System.Numerics;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class LegacyRibbonClipTests
{
    [Fact]
    public void ClipsBothBanksAtTheCornerOfACoveredTileButKeepsTheFallback()
    {
        Vector3 a = new(-6, 1, -4), b = new(-6, 1, 2);
        Vector3 c = new(0, 7, -4), d = new(0, 7, 2);
        // The centreline is north of the covered tile, but its southern bank
        // crosses into it. The uncovered area and interpolated heights survive.
        float area = 0;
        Assert.True(LegacyRibbonClip.EmitIfClipped(a, b, c, d, 8,
            (x, y) => x == -1 && y == -1, (p, q, r) =>
            {
                Assert.All(new[] { p, q, r }, v =>
                {
                    Assert.True(v.Z <= 0);
                    Assert.Equal(v.X + 7, v.Y);
                });
                area += MathF.Abs(Vector3.Cross(q - p, r - p).Y) * 0.5f;
            }));
        Assert.Equal(24, area);
    }

    [Fact]
    public void LeavesTheOriginalQuadUntouchedWhenNoTileCoversIt()
    {
        Assert.False(LegacyRibbonClip.EmitIfClipped(new(-2, 1, 1), new(-2, 1, -1),
            new(2, 1, 1), new(2, 1, -1), 8, (_, _) => false,
            (_, _, _) => throw new InvalidOperationException("Fallback should remain untouched")));
    }
}
