using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class NightCombatDynamicFxTests
{
    [Fact]
    public void MiddayAndNaN_StrictZeroBuildingFirelightAndUnitTracerBoost()
    {
        float[] daytimeElevations =
        [
            5.0f, 5.001f, 8.0f, 15.0f, 42.0f, 75.0f, 90.0f,
            float.NaN, float.PositiveInfinity, float.NegativeInfinity,
        ];

        foreach (float elev in daytimeElevations)
        {
            Assert.Equal(0.0f, CombatLightingModel.ComputeNightFactor(elev));
            Assert.Equal(1.0f, CombatLightingModel.ComputeNightTracerBoost(elev));

            var ruin = CombatLightingModel.ComputeBuildingFireLight(elev, fireIntensity: 1.0f, distanceM: 45.0f, timeSec: 12.3);
            Assert.False(ruin.Active);
            Assert.Equal(0.0f, ruin.Energy);
            Assert.Equal(0.0f, ruin.RangeM);
        }
    }

    [Fact]
    public void DuskToNightRamp_MonotonicAcrossFiveToMinusSixDegrees()
    {
        float[] elevations = [5.0f, 3.5f, 2.0f, 0.5f, 0.0f, -1.5f, -3.0f, -4.5f, -5.0f, -6.0f];

        float prevNight = -1.0f;
        float prevMuzzle = -1.0f;
        float prevAircraftFire = -1.0f;
        float prevBuilding = -1.0f;
        float prevTracer = -1.0f;

        foreach (float elev in elevations)
        {
            float night = CombatLightingModel.ComputeNightFactor(elev);
            var muzzle = CombatLightingModel.ComputeMuzzleFlashLight(elev, calibreMm: 20.0f, flashIntensity: 1.0f, timeSec: 1.0);
            var fire = CombatLightingModel.ComputeAircraftFireLight(elev, fireIntensity: 1.0f, timeSec: 1.0);
            var building = CombatLightingModel.ComputeBuildingFireLight(elev, fireIntensity: 0.9f, distanceM: 120.0f, timeSec: 1.0);
            float tracer = CombatLightingModel.ComputeNightTracerBoost(elev);

            Assert.True(night >= prevNight, $"NightFactor not monotonic at {elev} deg: {night} < {prevNight}");
            Assert.True(muzzle.Energy >= prevMuzzle, $"Muzzle energy not monotonic at {elev} deg: {muzzle.Energy} < {prevMuzzle}");
            Assert.True(fire.Energy >= prevAircraftFire, $"Aircraft fire energy not monotonic at {elev} deg: {fire.Energy} < {prevAircraftFire}");
            Assert.True(building.Energy >= prevBuilding, $"Building fire energy not monotonic at {elev} deg: {building.Energy} < {prevBuilding}");
            Assert.True(tracer >= prevTracer, $"Tracer boost not monotonic at {elev} deg: {tracer} < {prevTracer}");

            prevNight = night;
            prevMuzzle = muzzle.Energy;
            prevAircraftFire = fire.Energy;
            prevBuilding = building.Energy;
            prevTracer = tracer;
        }

        // Strict increase from midday (+5 deg) to full night (-6 deg); daylight muzzle light is strictly 0.
        Assert.Equal(0.0f, CombatLightingModel.ComputeNightFactor(5.0f));
        Assert.Equal(1.0f, CombatLightingModel.ComputeNightFactor(-6.0f));
        Assert.False(CombatLightingModel.ComputeMuzzleFlashLight(5.0f, 20.0f, 1.0f, 1.0).Active);
        Assert.Equal(0.0f, CombatLightingModel.ComputeMuzzleFlashLight(5.0f, 20.0f, 1.0f, 1.0).Energy);
        Assert.True(CombatLightingModel.ComputeMuzzleFlashLight(-6.0f, 20.0f, 1.0f, 1.0).Energy > 5.0f);
        Assert.True(CombatLightingModel.ComputeAircraftFireLight(-6.0f, 1.0f, 1.0).Energy
            > CombatLightingModel.ComputeAircraftFireLight(5.0f, 1.0f, 1.0).Energy * 4.0f);
        Assert.True(CombatLightingModel.ComputeBuildingFireLight(-6.0f, 0.9f, 120.0f, 1.0).Energy > 5.0f);
        Assert.True(CombatLightingModel.ComputeNightTracerBoost(-6.0f) > 1.5f);
    }

    [Fact]
    public void MuzzleFlashLight_CalibreScalingAndZeroWhenIdleOrDaylight()
    {
        // Zero / negative / NaN flashIntensity strictly turns the light off.
        foreach (float idle in new[] { 0.0f, -0.5f, float.NaN })
        {
            var off = CombatLightingModel.ComputeMuzzleFlashLight(-8.0f, 20.0f, idle, 2.5);
            Assert.False(off.Active);
            Assert.Equal(0.0f, off.Energy);
            Assert.Equal(0.0f, off.RangeM);
        }

        // Bright daylight (>= +5 deg) strictly yields 0.0 OmniLight3D energy (Spec 0093).
        foreach (float dayElev in new[] { 5.0f, 15.0f, 42.0f })
        {
            var dayLight = CombatLightingModel.ComputeMuzzleFlashLight(dayElev, 30.0f, 1.0f, 0.0);
            Assert.False(dayLight.Active);
            Assert.Equal(0.0f, dayLight.Energy);
        }

        // Strictly ordered calibre scaling at dusk & night: 30 mm > 20 mm > 12.7 mm > 7.7 mm.
        foreach (float elev in new[] { -8.0f, 0.0f })
        {
            var c77 = CombatLightingModel.ComputeMuzzleFlashLight(elev, 7.7f, 0.9f, 0.0);
            var c127 = CombatLightingModel.ComputeMuzzleFlashLight(elev, 12.7f, 0.9f, 0.0);
            var c20 = CombatLightingModel.ComputeMuzzleFlashLight(elev, 20.0f, 0.9f, 0.0);
            var c30 = CombatLightingModel.ComputeMuzzleFlashLight(elev, 30.0f, 0.9f, 0.0);

            Assert.True(c77.Active && c127.Active && c20.Active && c30.Active);
            Assert.True(c30.Energy > c20.Energy, $"30mm ({c30.Energy}) <= 20mm ({c20.Energy}) at {elev} deg");
            Assert.True(c20.Energy > c127.Energy, $"20mm ({c20.Energy}) <= 12.7mm ({c127.Energy}) at {elev} deg");
            Assert.True(c127.Energy > c77.Energy, $"12.7mm ({c127.Energy}) <= 7.7mm ({c77.Energy}) at {elev} deg");

            Assert.True(c30.RangeM > c20.RangeM);
            Assert.True(c20.RangeM > c127.RangeM);
            Assert.True(c127.RangeM > c77.RangeM);

            // Warm amber-orange colour signature (R > G > B).
            Assert.True(c20.R > c20.G && c20.G > c20.B);
        }

        // Verify projectile mass to calibre mapping across WW2 fleet weapons.
        Assert.Equal(7.7f, CombatLightingModel.InferCalibreMm(0.011));
        Assert.Equal(12.7f, CombatLightingModel.InferCalibreMm(0.046));
        Assert.Equal(20.0f, CombatLightingModel.InferCalibreMm(0.130));
        Assert.Equal(30.0f, CombatLightingModel.InferCalibreMm(0.330));
    }

    [Fact]
    public void BuildingFireLight_AttenuatesSmoothlyTo600mAndOutputsAreFiniteBounded()
    {
        float[] distances = [0.0f, 80.0f, 200.0f, 350.0f, 500.0f, 599.0f, 600.0f, 900.0f];
        float prevEnergy = float.PositiveInfinity;

        foreach (float dist in distances)
        {
            var sample = CombatLightingModel.ComputeBuildingFireLight(-8.0f, 1.0f, dist, 4.2);
            AssertFiniteBounded(sample);
            Assert.True(sample.Energy <= prevEnergy, $"Distance {dist}m energy {sample.Energy} > {prevEnergy}");
            prevEnergy = sample.Energy;
        }

        Assert.True(CombatLightingModel.ComputeBuildingFireLight(-8.0f, 1.0f, 50.0f, 4.2).Active);
        Assert.False(CombatLightingModel.ComputeBuildingFireLight(-8.0f, 1.0f, 600.0f, 4.2).Active);
        Assert.Equal(0.0f, CombatLightingModel.ComputeBuildingFireLight(-8.0f, 1.0f, 600.0f, 4.2).Energy);
        Assert.False(CombatLightingModel.ComputeBuildingFireLight(-8.0f, 0.0f, 50.0f, 4.2).Active);
        Assert.False(CombatLightingModel.ComputeBuildingFireLight(-8.0f, float.NaN, 50.0f, 4.2).Active);
        Assert.False(CombatLightingModel.ComputeBuildingFireLight(-8.0f, 1.0f, float.NaN, 4.2).Active);

        // Edge-case non-finite inputs across all model functions remain finite & bounded.
        AssertFiniteBounded(CombatLightingModel.ComputeMuzzleFlashLight(float.NaN, float.NaN, 0.5f, double.NaN));
        AssertFiniteBounded(CombatLightingModel.ComputeMuzzleFlashLight(-12.0f, float.PositiveInfinity, 5.0f, 1e12));
        AssertFiniteBounded(CombatLightingModel.ComputeAircraftFireLight(float.NaN, 0.8f, double.NegativeInfinity));
        AssertFiniteBounded(CombatLightingModel.ComputeAircraftFireLight(-12.0f, 0.0f, 0.0));
        AssertFiniteBounded(CombatLightingModel.ComputeBuildingFireLight(-12.0f, 3.0f, -10.0f, double.PositiveInfinity));
    }

    [Fact]
    public void SteadyStateEvaluation_ZeroHeapAllocations()
    {
        float sink = 0.0f;

        void RunPass()
        {
            for (int i = 0; i < 64; i++)
            {
                float elev = -8.0f + i * 0.25f;
                double t = i * 0.016;
                var m = CombatLightingModel.ComputeMuzzleFlashLight(elev, 20.0f, 0.85f, t);
                var f = CombatLightingModel.ComputeAircraftFireLight(elev, 0.70f, t);
                var b = CombatLightingModel.ComputeBuildingFireLight(elev, 0.90f, i * 8.0f, t);
                float tr = CombatLightingModel.ComputeNightTracerBoost(elev);
                float cal = CombatLightingModel.InferCalibreMm(0.046 + (i & 3) * 0.08);
                sink += m.Energy + f.Energy + b.Energy + tr + cal;
            }
        }

        // Warm up JIT.
        RunPass();

        long allocated = AllocationProbe.MinAllocatedBytes(RunPass);
        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }

    private static void AssertFiniteBounded(CombatLightingModel.CombatLightSample s)
    {
        Assert.True(float.IsFinite(s.Energy) && s.Energy >= 0.0f && s.Energy <= 20.0f);
        Assert.True(float.IsFinite(s.RangeM) && s.RangeM >= 0.0f && s.RangeM <= 100.0f);
        Assert.True(float.IsFinite(s.R) && s.R >= 0.0f && s.R <= 1.0f);
        Assert.True(float.IsFinite(s.G) && s.G >= 0.0f && s.G <= 1.0f);
        Assert.True(float.IsFinite(s.B) && s.B >= 0.0f && s.B <= 1.0f);
    }
}
