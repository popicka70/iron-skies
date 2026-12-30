using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class AirframeDamageVisualModelTests
{
    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));

    [Theory]
    [InlineData("spitfire-mk9", 1)]
    [InlineData("p38j", 2)]
    [InlineData("ju52-3m", 3)]
    [InlineData("b17g", 4)]
    public void FractureBounds_OrderAndClearFuselageAndTailplane(string aircraftId, int expectedEngines)
    {
        AircraftDefinition def = Load(aircraftId);
        Assert.Equal(expectedEngines, def.EngineCount);
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);

        AirframeDamageVisualModel.FractureBounds bounds = AirframeDamageVisualModel.ComputeFractureBounds(layout);

        // Wing cut X ordering and fuselage wall clearance.
        Assert.True(bounds.WingCutX.Y < bounds.WingCutX.X);
        Assert.True(bounds.WingCutX.X < 0.0f);
        Assert.True(bounds.WingCutX.Z > 0.0f);
        Assert.True(bounds.WingCutX.W > bounds.WingCutX.Z);
        Assert.Equal(-bounds.WingCutX.X, bounds.WingCutX.Z, 1e-4f);
        Assert.Equal(-bounds.WingCutX.Y, bounds.WingCutX.W, 1e-4f);
        Assert.True(MathF.Abs(bounds.WingCutX.X) >= bounds.FuselageRadiusM * 0.95f);

        // Longitudinal ordering: wingZMin < rearFuseZ < tailplaneZ.
        float wingZMin = bounds.TailCutZY.W;
        float rearFuseZ = bounds.TailCutZY.X;
        float tailplaneZ = bounds.TailCutZY.Y;
        Assert.True(wingZMin < rearFuseZ);
        Assert.True(rearFuseZ < tailplaneZ);
        Assert.True(bounds.FinHeightM > 0.25f);

        // Wing-mounted engines (|by| > fuseRadius) must fall behind wingZMin so nacelles shear cleanly.
        for (int i = 0; i < layout.Volumes.Length; i++)
        {
            DamagePartVolume v = layout.Volumes[i];
            if (v.PartId is AirframePartId.Engine0 or AirframePartId.Engine1
                or AirframePartId.Engine2 or AirframePartId.Engine3 &&
                System.Math.Abs(v.CenterBody.Y) > bounds.FuselageRadiusM)
            {
                float engLeadZ = (float)(-v.CenterBody.X - v.HalfExtentsBody.X);
                Assert.True(wingZMin <= engLeadZ, $"{aircraftId} {v.PartId}: wingZMin {wingZMin} > {engLeadZ}");
            }
        }
    }

    [Fact]
    public void BreakStubs_RespectParentCascade_AndAlignWithFracturePlanes()
    {
        AircraftDefinition b17 = Load("b17g");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(b17);
        AirframeDamageVisualModel.FractureBounds bounds = AirframeDamageVisualModel.ComputeFractureBounds(layout);
        Span<AirframeDamageVisualModel.BreakStubSpec> stubs =
            stackalloc AirframeDamageVisualModel.BreakStubSpec[AirframeDamageVisualModel.MaxBreakStubs];

        // Intact aircraft exposes zero stubs.
        int n = AirframeDamageVisualModel.FillBreakStubs(stubs, 0u, in bounds, layout);
        Assert.Equal(AirframeDamageVisualModel.MaxBreakStubs, n);
        for (int i = 0; i < n; i++)
        {
            Assert.False(stubs[i].IsExposed);
        }

        // Outer wing loss exposes only WingOuterL stub on the exact outer fracture plane.
        uint outerMask = AirframePartHierarchy.DescendantMaskOf(AirframePartId.WingOuterL);
        AirframeDamageVisualModel.FillBreakStubs(stubs, outerMask, in bounds, layout);
        AirframeDamageVisualModel.BreakStubSpec outerStub = FindStub(stubs, AirframePartId.WingOuterL);
        Assert.True(outerStub.IsExposed);
        Assert.Equal(bounds.WingCutX.Y, outerStub.CenterGodot.X, 1e-4f);
        Assert.Equal(AirframeDamageVisualModel.StubNormalAxis.NegX, outerStub.NormalAxis);
        Assert.False(FindStub(stubs, AirframePartId.WingInnerL).IsExposed);

        // Inner wing loss hides child WingOuterL stub and exposes only WingInnerL.
        uint innerMask = AirframePartHierarchy.DescendantMaskOf(AirframePartId.WingInnerL);
        AirframeDamageVisualModel.FillBreakStubs(stubs, innerMask, in bounds, layout);
        Assert.True(FindStub(stubs, AirframePartId.WingInnerL).IsExposed);
        Assert.False(FindStub(stubs, AirframePartId.WingOuterL).IsExposed);
        Assert.Equal(bounds.WingCutX.X, FindStub(stubs, AirframePartId.WingInnerL).CenterGodot.X, 1e-4f);

        // Rear fuselage loss hides tailplane and fin stubs so nothing floats in mid-air.
        uint rearMask = AirframePartHierarchy.DescendantMaskOf(AirframePartId.FuselageRear);
        AirframeDamageVisualModel.FillBreakStubs(stubs, rearMask, in bounds, layout);
        Assert.True(FindStub(stubs, AirframePartId.FuselageRear).IsExposed);
        Assert.Equal(bounds.TailCutZY.X, FindStub(stubs, AirframePartId.FuselageRear).CenterGodot.Z, 1e-4f);
        Assert.Equal(AirframeDamageVisualModel.StubNormalAxis.PosZ, FindStub(stubs, AirframePartId.FuselageRear).NormalAxis);
        Assert.False(FindStub(stubs, AirframePartId.TailplaneL).IsExposed);
        Assert.False(FindStub(stubs, AirframePartId.TailplaneR).IsExposed);
        Assert.False(FindStub(stubs, AirframePartId.Fin).IsExposed);

        // Independent fin loss exposes only the fin stub at finY.
        uint finMask = AirframePartHierarchy.DescendantMaskOf(AirframePartId.Fin);
        AirframeDamageVisualModel.FillBreakStubs(stubs, finMask, in bounds, layout);
        AirframeDamageVisualModel.BreakStubSpec finStub = FindStub(stubs, AirframePartId.Fin);
        Assert.True(finStub.IsExposed);
        Assert.Equal(bounds.TailCutZY.Z, finStub.CenterGodot.Y, 1e-4f);
        Assert.Equal(AirframeDamageVisualModel.StubNormalAxis.PosY, finStub.NormalAxis);
    }

    /// <summary>Both fins, booms and wings get a stub where they stand; a fin leaves with the tailplane it stands on.</summary>
    [Theory]
    [InlineData("b24j", AirframePartId.Fin, 2)]
    [InlineData("p38j", AirframePartId.FuselageRear, 2)]
    [InlineData("po2", AirframePartId.WingInnerL, 2)]
    [InlineData("b17g", AirframePartId.Fin, 1)]
    [InlineData("b17g", AirframePartId.WingOuterL, 1)] // several pieces along the span, one panel
    [InlineData("ho229-v3", AirframePartId.Fin, 0)]    // has none
    public void BreakStubs_OnePerStandingPiece(string id, AirframePartId part, int expected)
    {
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(Load(id));
        AirframeDamageVisualModel.FractureBounds bounds = AirframeDamageVisualModel.ComputeFractureBounds(layout);
        var stubs = new AirframeDamageVisualModel.BreakStubSpec[AirframeDamageVisualModel.MaxBreakStubs];

        AirframeDamageVisualModel.FillBreakStubs(stubs, AirframePartHierarchy.Mask(part), in bounds, layout);
        AirframeDamageVisualModel.BreakStubSpec[] shown = stubs.Where(s => s.IsExposed).ToArray();
        Assert.Equal(expected, shown.Length);
        Assert.All(shown, s => Assert.Equal(part, s.PartId));
        if (expected == 2 && part != AirframePartId.WingInnerL)
        {
            Assert.Equal(-shown[0].CenterGodot.X, shown[1].CenterGodot.X, 1e-4f);
            Assert.True(MathF.Abs(shown[0].CenterGodot.X) > 1.0f);
        }

        if (id == "b24j")
        {
            uint mask = AirframePartHierarchy.Mask(part) | AirframePartHierarchy.Mask(AirframePartId.TailplaneL);
            AirframeDamageVisualModel.FillBreakStubs(stubs, mask, in bounds, layout);
            Assert.True(Assert.Single(stubs, s => s.IsExposed && s.PartId == part).CenterGodot.X > 0.0f);
        }
    }

    /// <summary>The torn edge swings to both sides of its cut; a lost wing or fin must not open its neighbour.</summary>
    [Theory]
    [InlineData("b17g")]
    [InlineData("b24j")]
    [InlineData("yak9")]
    public void Cuts_StayOffTheFuselageAndTheTailplane(string id)
    {
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(Load(id));
        AirframeDamageVisualModel.FractureBounds b = AirframeDamageVisualModel.ComputeFractureBounds(layout);
        float tear = 0.5f * System.Math.Clamp(b.WingCutX.W * 0.065f, 0.14f, 0.55f);
        float fuselage = b.FuselageRadiusM - 0.09f; // the volume reaches 90 mm further, to the wing
        Assert.True(b.WingCutX.Z - tear >= fuselage);

        uint fin = AirframePartHierarchy.Mask(AirframePartId.Fin);
        float z = b.TailShape.W + 0.1f, above = b.TailCutZY.Z + 0.4f;
        float finX = b.TailShape.Y;
        Assert.True(AirframeDamageVisualModel.IsPointDetached(finX, above, z, fin, in b));
        Assert.False(AirframeDamageVisualModel.IsPointDetached(0.5f * (finX + (finX > 0.0f ? 0.0f : 2.0f)), above, z, fin, in b));
    }

    [Fact]
    public void LostInnerWing_TakesItsTailBoomAndFin_AndLeavesTheOtherSide()
    {
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(Load("p38j"));
        AirframeDamageVisualModel.FractureBounds b = AirframeDamageVisualModel.ComputeFractureBounds(layout);
        uint wing = AirframePartHierarchy.Mask(AirframePartId.WingInnerL);

        Assert.True(AirframeDamageVisualModel.IsPointDetached(-2.4f, 0.0f, 4.5f, wing, in b)); // boom
        Assert.True(AirframeDamageVisualModel.IsPointDetached(-2.4f, 1.3f, 7.0f, wing, in b)); // fin
        Assert.False(AirframeDamageVisualModel.IsPointDetached(2.4f, 0.0f, 4.5f, wing, in b));
        Assert.False(AirframeDamageVisualModel.IsPointDetached(-1.0f, 0.5f, 7.2f, wing, in b)); // tailplane between the booms

        // No stub of the lost boom hangs in the air when the rear fuselage and the fin go, too.
        uint all = wing | AirframePartHierarchy.Mask(AirframePartId.FuselageRear);
        Span<AirframeDamageVisualModel.BreakStubSpec> stubs = stackalloc AirframeDamageVisualModel.BreakStubSpec[AirframeDamageVisualModel.MaxBreakStubs];
        int count = AirframeDamageVisualModel.FillBreakStubs(stubs, all, in b, layout);
        int left = 0, right = 0;
        for (int i = 0; i < count; i++)
        {
            if (!stubs[i].IsExposed || stubs[i].PartId != AirframePartId.FuselageRear) continue;
            if (stubs[i].CenterGodot.X < 0.0f) left++; else right++;
        }
        Assert.Equal((0, 1), (left, right));
    }

    [Theory]
    [InlineData("b17g")]
    [InlineData("p51d-25")]
    public void LostInnerWing_WithoutBooms_LeavesTheTail(string id)
    {
        AirframeDamageVisualModel.FractureBounds b = AirframeDamageVisualModel.ComputeFractureBounds(Load(id));
        Assert.Equal(0.0f, b.BoomX);
        Assert.False(AirframeDamageVisualModel.IsPointDetached(
            -1.5f, 0.5f, b.TailCutZY.Y + 0.5f, AirframePartHierarchy.Mask(AirframePartId.WingInnerL), in b));
    }

    [Fact]
    public void PartsTheShaderDoesNotCut_AreLostWithWhatCarriesThem()
    {
        // Glass of the B-17 tail turret, measured on LOD0.
        AirframeDamageVisualModel.FractureBounds b = AirframeDamageVisualModel.ComputeFractureBounds(Load("b17g"));
        AirframeDamageVisualModel.Vec3F min = new(-0.33f, -1.22f, 15.64f), max = new(0.33f, -0.01f, 16.46f);
        Assert.True(AirframeDamageVisualModel.IsBoxDetached(min, max, AirframePartHierarchy.Mask(AirframePartId.FuselageRear), in b));
        Assert.False(AirframeDamageVisualModel.IsBoxDetached(min, max, 0u, in b));
        Assert.False(AirframeDamageVisualModel.IsBoxDetached(
            min, max, AirframePartHierarchy.Mask(AirframePartId.WingInnerL) | AirframePartHierarchy.Mask(AirframePartId.Fin), in b));
        // The hub of the inner port propeller, ahead of the wing, goes with the port wing only.
        AirframeDamageVisualModel.Vec3F hub = new(-3.22f, -0.52f, -4.6f);
        Assert.True(AirframeDamageVisualModel.IsBoxDetached(hub, hub, AirframePartHierarchy.Mask(AirframePartId.WingInnerL), in b));
        Assert.False(AirframeDamageVisualModel.IsBoxDetached(hub, hub, AirframePartHierarchy.Mask(AirframePartId.WingInnerR), in b));
        // A mesh that also reaches the front stays: the shader cuts it.
        Assert.False(AirframeDamageVisualModel.IsBoxDetached(
            new(-0.33f, -1.22f, -2.0f), max, AirframePartHierarchy.Mask(AirframePartId.FuselageRear), in b));
    }

    [Fact]
    public void SurfaceState_HandlesIntact_Jammed_FreeFloating_AndDetached()
    {
        uint aileronBit = AirframePartHierarchy.Mask(AirframePartId.AileronL);

        // Intact tracks live command.
        AirframeDamageVisualModel.SurfaceVisualState intact = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.AileronL, 0u, 0u, 0u,
            commandedDeflection: 0.5, jammedDeflection: -0.9, maxDeflectionDeg: 20.0f,
            speedMs: 110.0, timeSec: 2.0);
        Assert.True(intact.Visible);
        Assert.Equal(10.0f, intact.DeflectionDeg, 1e-4f);

        // Jammed ignores live pilot command and holds locked deflection.
        AirframeDamageVisualModel.SurfaceVisualState jammed = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.AileronL, 0u, aileronBit, 0u,
            commandedDeflection: 1.0, jammedDeflection: -0.65, maxDeflectionDeg: 20.0f,
            speedMs: 110.0, timeSec: 2.0);
        Assert.True(jammed.Visible);
        Assert.Equal(-13.0f, jammed.DeflectionDeg, 1e-4f);

        // Free-floating parked aircraft droops statically without flutter.
        AirframeDamageVisualModel.SurfaceVisualState parkedFree = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.ElevatorL, 0u, 0u, AirframePartHierarchy.Mask(AirframePartId.ElevatorL),
            commandedDeflection: -1.0, jammedDeflection: 0.0, maxDeflectionDeg: 25.0f,
            speedMs: 0.0, timeSec: 1.5, droopBiasDeg: 12.0f);
        Assert.True(parkedFree.Visible);
        Assert.Equal(12.0f, parkedFree.DeflectionDeg, 1e-4f);

        // Free-floating in flight is deterministic, bounded, and oscillates over time.
        uint elevBit = AirframePartHierarchy.Mask(AirframePartId.ElevatorL);
        AirframeDamageVisualModel.SurfaceVisualState f1 = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.ElevatorL, 0u, 0u, elevBit,
            commandedDeflection: 1.0, jammedDeflection: 0.0, maxDeflectionDeg: 25.0f,
            speedMs: 120.0, timeSec: 0.5, droopBiasDeg: 12.0f);
        AirframeDamageVisualModel.SurfaceVisualState f1Repeat = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.ElevatorL, 0u, 0u, elevBit,
            commandedDeflection: -1.0, jammedDeflection: 0.0, maxDeflectionDeg: 25.0f,
            speedMs: 120.0, timeSec: 0.5, droopBiasDeg: 12.0f);
        AirframeDamageVisualModel.SurfaceVisualState f2 = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.ElevatorL, 0u, 0u, elevBit,
            commandedDeflection: 1.0, jammedDeflection: 0.0, maxDeflectionDeg: 25.0f,
            speedMs: 120.0, timeSec: 0.62, droopBiasDeg: 12.0f);
        Assert.Equal(f1.DeflectionDeg, f1Repeat.DeflectionDeg, 1e-6f);
        Assert.NotEqual(f1.DeflectionDeg, f2.DeflectionDeg);
        Assert.InRange(f1.DeflectionDeg, -25.0f, 25.0f);
        Assert.InRange(f2.DeflectionDeg, -25.0f, 25.0f);

        // Detached directly or via parent wing hides the surface.
        AirframeDamageVisualModel.SurfaceVisualState detached = AirframeDamageVisualModel.ComputeSurfaceState(
            AirframePartId.AileronL, AirframePartHierarchy.Mask(AirframePartId.WingOuterL), aileronBit, 0u,
            commandedDeflection: 1.0, jammedDeflection: 0.5, maxDeflectionDeg: 20.0f,
            speedMs: 120.0, timeSec: 1.0);
        Assert.False(detached.Visible);
        Assert.Equal(0.0f, detached.DeflectionDeg);

        // Damaged wing flaps (free-floating or jammed) clamp to [0, +maxDeg] so they never clip up into the wing.
        foreach (AirframePartId flapPart in new[] { AirframePartId.FlapL, AirframePartId.FlapR })
        {
            uint flapBit = AirframePartHierarchy.Mask(flapPart);
            for (int step = 0; step < 40; step++)
            {
                var freeFlap = AirframeDamageVisualModel.ComputeSurfaceState(
                    flapPart, 0u, 0u, flapBit,
                    commandedDeflection: 0.0, jammedDeflection: 0.0, maxDeflectionDeg: 50.0f,
                    speedMs: 130.0, timeSec: step * 0.13, droopBiasDeg: 8.0f);
                Assert.True(freeFlap.Visible);
                Assert.InRange(freeFlap.DeflectionDeg, 0.0f, 50.0f);
            }

            var jammedNeg = AirframeDamageVisualModel.ComputeSurfaceState(
                flapPart, 0u, flapBit, 0u,
                commandedDeflection: 0.5, jammedDeflection: -0.75, maxDeflectionDeg: 50.0f,
                speedMs: 110.0, timeSec: 1.0);
            Assert.True(jammedNeg.Visible);
            Assert.Equal(0.0f, jammedNeg.DeflectionDeg, 1e-4f);
        }
    }

    [Theory]
    [InlineData("spitfire-mk9", 1, 1)]
    [InlineData("p38j", 2, 3)]
    [InlineData("b17g", 4, 3)]
    public void TankAndEngineAnchors_MapCorrectlyToGodotFrame(string aircraftId, int expectedEngines, int expectedTanks)
    {
        AircraftDefinition def = Load(aircraftId);
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(def);
        Span<AirframeDamageVisualModel.AnchorSpec> tanks = stackalloc AirframeDamageVisualModel.AnchorSpec[3];
        Span<AirframeDamageVisualModel.AnchorSpec> engines = stackalloc AirframeDamageVisualModel.AnchorSpec[4];

        int tankCount = AirframeDamageVisualModel.FillTankAnchors(tanks, layout);
        Assert.Equal(expectedTanks, tankCount);
        for (int t = 0; t < tankCount; t++)
        {
            if (tanks[t].PartId == AirframePartId.FuelTankMain)
            {
                Assert.Equal(0, tanks[t].Index);
                Assert.Equal(0.0f, tanks[t].PositionGodot.X, 1e-4f);
            }
            else if (tanks[t].PartId == AirframePartId.FuelTankWingL)
            {
                Assert.Equal(1, tanks[t].Index);
                Assert.True(tanks[t].PositionGodot.X < 0.0f);
            }
            else
            {
                Assert.Equal(AirframePartId.FuelTankWingR, tanks[t].PartId);
                Assert.Equal(2, tanks[t].Index);
                Assert.True(tanks[t].PositionGodot.X > 0.0f);
            }

            // Zone fire anchors match populated tank anchors.
            Assert.Equal(tanks[t].PositionGodot, AirframeDamageVisualModel.GetZoneFireAnchorGodot(tanks[t].Index, layout));
        }

        int engCount = AirframeDamageVisualModel.FillEngineAnchors(engines, layout, def.EngineCount);
        Assert.Equal(expectedEngines, engCount);
        for (int e = 0; e < engCount; e++)
        {
            Assert.Equal((AirframePartId)((int)AirframePartId.Engine0 + e), engines[e].PartId);
            Assert.Equal(e, engines[e].Index);
            // Forward engines (+X body) sit at negative Z in Godot local coordinates.
            Assert.True(engines[e].PositionGodot.Z < 0.0f);
        }
    }

    [Fact]
    public void ShaderUniforms_AndZoneFireIntensity_HandleIntact_Damaged_RemoteBurning_AndShortSpans()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(spitfire);
        AirframeDamageVisualModel.FractureBounds bounds = AirframeDamageVisualModel.ComputeFractureBounds(layout);
        var state = new AirframeDamageState(1);

        AirframeDamageVisualModel.DamageShaderUniforms intact = AirframeDamageVisualModel.ComputeShaderUniforms(state, in bounds);
        Assert.Equal(0u, intact.DetachedMask);
        Assert.Equal(new AirframeDamageVisualModel.Vec4F(0, 0, 0, 0), intact.DamageScorch);
        Assert.Equal(new AirframeDamageVisualModel.Vec4F(0, 0, 0, 0), intact.PanelDamage);

        state.DamagePart(AirframePartId.WingOuterL, 0.50);
        state.IgniteZone(1, 0.72);
        AirframeDamageVisualModel.DamageShaderUniforms damaged = AirframeDamageVisualModel.ComputeShaderUniforms(state, in bounds);
        Assert.Equal(0.50f, damaged.PanelDamage.X, 1e-4f);
        Assert.Equal(0.0f, damaged.PanelDamage.Y, 1e-4f);
        Assert.Equal(0.72f, damaged.DamageScorch.Y, 1e-4f);
        Assert.True(damaged.DamageScorch.W > 0.5f);

        // Remote client burningMask fallback when local zoneFire is 0.
        Assert.Equal(AirframeDamageVisualModel.RemoteBurningFallbackIntensity,
            AirframeDamageVisualModel.ComputeZoneFireIntensity(2, burningMask: 1u << 2, zoneFireLevel: 0.0), 1e-5f);
        Assert.Equal(0.0f, AirframeDamageVisualModel.ComputeZoneFireIntensity(9, burningMask: 0xFFu, zoneFireLevel: 0.8));

        // Short span safely defaults missing integrities to intact (1.0).
        Span<double> shortSpan = stackalloc double[2] { 0.4, 1.0 };
        AirframeDamageVisualModel.DamageShaderUniforms partial = AirframeDamageVisualModel.ComputeShaderUniforms(
            0u, 0u, 0.0, 0.0, 0.0, shortSpan, in bounds);
        Assert.Equal(0.6f, partial.PanelDamage.W, 1e-4f);
        Assert.Equal(0.0f, partial.PanelDamage.X, 1e-4f);
    }

    [Fact]
    public void HotPathHelpers_AllocateZeroBytes()
    {
        AircraftDefinition b17 = Load("b17g");
        AirframeHitboxLayout layout = AirframeHitboxLayout.FromDefinition(b17);
        AirframeDamageVisualModel.FractureBounds bounds = AirframeDamageVisualModel.ComputeFractureBounds(layout);
        var state = new AirframeDamageState(4);
        state.DetachPart(AirframePartId.WingOuterL);
        state.IgniteZone(1, 0.6);

        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            Span<AirframeDamageVisualModel.BreakStubSpec> stubs =
                stackalloc AirframeDamageVisualModel.BreakStubSpec[AirframeDamageVisualModel.MaxBreakStubs];
            Span<AirframeDamageVisualModel.AnchorSpec> tanks = stackalloc AirframeDamageVisualModel.AnchorSpec[3];
            Span<AirframeDamageVisualModel.AnchorSpec> engines = stackalloc AirframeDamageVisualModel.AnchorSpec[4];

            _ = AirframeDamageVisualModel.FillBreakStubs(stubs, state.DetachedMask, in bounds, layout);
            _ = AirframeDamageVisualModel.FillTankAnchors(tanks, layout);
            _ = AirframeDamageVisualModel.FillEngineAnchors(engines, layout, 4);
            _ = AirframeDamageVisualModel.ComputeSurfaceState(
                AirframePartId.AileronR, state.DetachedMask, state.JammedMask, state.FreeFloatingMask,
                0.2, 0.0, 22.0f, 105.0, 3.25, 4.0f);
            _ = AirframeDamageVisualModel.ComputeShaderUniforms(state, in bounds);
        });

        Assert.Equal(0L, bytes);
    }

    private static AirframeDamageVisualModel.BreakStubSpec FindStub(
        ReadOnlySpan<AirframeDamageVisualModel.BreakStubSpec> stubs,
        AirframePartId part)
    {
        for (int i = 0; i < stubs.Length; i++)
        {
            if (stubs[i].PartId == part)
            {
                return stubs[i];
            }
        }
        throw new InvalidOperationException($"Missing stub for {part}");
    }

    [Fact]
    public void AerialWires_GoWithTheTailTheyEndOn_AndOnlyWithIt()
    {
        int types = 0;
        foreach (string dir in Directory.GetDirectories(Path.Combine(AppContext.BaseDirectory, "aircraft")))
        {
            string file = Path.Combine(dir, "damage.json");
            if (!File.Exists(file)) continue;
            string id = Path.GetFileName(dir);
            AirframeDamageVisualModel.AerialWire[] wires = AirframeDamageVisualModel.ParseAerialWires(File.ReadAllText(file))
                .Where(w => w.End != w.Path[0]).ToArray();  // the rest are masts
            if (wires.Length == 0) continue;
            types++;
            AirframeDamageVisualModel.FractureBounds b =
                AirframeDamageVisualModel.ComputeFractureBounds(AircraftLoader.LoadFromDirectory(dir));
            var from = new AirframeDamageVisualModel.Vec3F[AirframeDamageVisualModel.MaxWireSegments];
            var to = new AirframeDamageVisualModel.Vec3F[AirframeDamageVisualModel.MaxWireSegments];
            int all = wires.Sum(w => w.Path.Length - 1);
            int Lost(AirframePartId part) =>
                AirframeDamageVisualModel.FillLostWires(wires, AirframePartHierarchy.Mask(part), in b, from, to);

            Assert.True(Lost(AirframePartId.FuselageRear) == all, $"{id}: rear fuselage");
            Assert.True(Lost(AirframePartId.Fin) == all, $"{id}: fin {Lost(AirframePartId.Fin)} of {all}");
            Assert.True(Lost(AirframePartId.WingOuterL) == 0, $"{id}: outer wing");
        }
        Assert.True(types >= 25, $"{types} types with wires");
    }

    [Theory]
    [InlineData("la7", AirframePartId.FuselageRear, true)]   // foot behind the cut, tip in front of it
    [InlineData("la7", AirframePartId.Fin, false)]
    [InlineData("bf109-g6", AirframePartId.FuselageRear, false)] // stands on the cockpit section
    public void AerialMast_GoesOnlyWhenItsFootIsLost(string id, AirframePartId lost, bool gone)
    {
        string dir = Path.Combine(AppContext.BaseDirectory, "aircraft", id);
        AirframeDamageVisualModel.AerialWire mast = Assert.Single(
            AirframeDamageVisualModel.ParseAerialWires(File.ReadAllText(Path.Combine(dir, "damage.json"))), w => w.End == w.Path[0]);
        AirframeDamageVisualModel.FractureBounds b =
            AirframeDamageVisualModel.ComputeFractureBounds(AircraftLoader.LoadFromDirectory(dir));
        var from = new AirframeDamageVisualModel.Vec3F[2];
        var to = new AirframeDamageVisualModel.Vec3F[2];

        int count = AirframeDamageVisualModel.FillLostWires([mast], AirframePartHierarchy.Mask(lost), in b, from, to);

        Assert.Equal(gone, count > 0);
    }

    [Fact]
    public void HasExteriorVisualDamage_IgnoresInternalFatigueLinkageAndEquipment_DetectsExteriorAndFire()
    {
        var internalOnly = new AirframeDamageState(engineCount: 1);
        Assert.False(AirframeDamageVisualModel.HasExteriorVisualDamage(internalOnly));

        // Internal-only state (wing crack fatigue, severed linkages, wounded pilot, stuck throttle, equipment faults)
        // flips IsIntact -> false but must NOT trigger exterior fracture material cloning.
        internalOnly.AddWingFatigue(0, 0.12);
        internalOnly.AddWingFatigue(1, 0.08);
        internalOnly.SeverControlRun(ControlRunAxis.Elevator, bypassRedundancy: true);
        internalOnly.DamageTrimTab(0, 0.5);
        internalOnly.DamageMassBalance(AirframePartId.AileronR, 0.5);
        internalOnly.StickEngineControls(0);
        internalOnly.DamagePilot(severe: false);
        internalOnly.FailEquipment(EquipmentFailureFlags.Electrical | EquipmentFailureFlags.Hydraulics);
        Assert.False(internalOnly.IsIntact);
        Assert.False(AirframeDamageVisualModel.HasExteriorVisualDamage(internalOnly));

        // Zero allocations on hot frame check.
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 1000; i++)
            {
                _ = AirframeDamageVisualModel.HasExteriorVisualDamage(internalOnly);
            }
        });
        Assert.Equal(0L, alloc);

        // Any of the 11 exterior shader panels dropping below 1.0 integrity triggers exterior visuals.
        AirframePartId[] exteriorPanels =
        [
            AirframePartId.WingInnerL, AirframePartId.WingOuterL,
            AirframePartId.WingInnerR, AirframePartId.WingOuterR,
            AirframePartId.FuselageRear, AirframePartId.Fin,
            AirframePartId.TailplaneL, AirframePartId.TailplaneR,
            AirframePartId.FuselageCenter, AirframePartId.FuselageFront,
            AirframePartId.Cockpit,
        ];
        foreach (AirframePartId panel in exteriorPanels)
        {
            var panelState = new AirframeDamageState(engineCount: 1);
            panelState.DamagePart(panel, 0.10);
            Assert.True(AirframeDamageVisualModel.HasExteriorVisualDamage(panelState),
                $"Exterior panel {panel} integrity < 1.0 must return true.");
        }

        // Detached part (even non-panel like Propeller0), BurningMask, and ZoneFire all return true.
        var detached = new AirframeDamageState(engineCount: 1);
        detached.DetachPart(AirframePartId.Propeller0);
        Assert.True(AirframeDamageVisualModel.HasExteriorVisualDamage(detached));

        var burning = new AirframeDamageState(engineCount: 1);
        burning.IgniteEngine(0, 0.5);
        Assert.True(AirframeDamageVisualModel.HasExteriorVisualDamage(burning));

        var zoneFire = new AirframeDamageState(engineCount: 1);
        zoneFire.IgniteZone(1, 0.4);
        Assert.True(AirframeDamageVisualModel.HasExteriorVisualDamage(zoneFire));
    }
}
