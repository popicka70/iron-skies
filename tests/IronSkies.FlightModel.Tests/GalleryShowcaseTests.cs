using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class GalleryShowcaseTests
{
    [Theory]
    [InlineData("fw190-a8", 12.2)]
    [InlineData("p38j", 5.7)]
    [InlineData("b25j", 0.0)]
    public void ParkedStance_PutsAllWheelsOnThePad(string id, double pitchDeg)
    {
        AircraftDefinition d = AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));
        GalleryShowcaseModel.ParkedStance stance = GalleryShowcaseModel.ResolveParkedStance(d);
        Assert.Equal(pitchDeg, stance.PitchRad * 57.29578, 0.1);
        foreach (GearLeg leg in d.GearLegs)
        {
            double y = leg.ContactBody.X * System.Math.Sin(stance.PitchRad) - leg.ContactBody.Z * System.Math.Cos(stance.PitchRad);
            Assert.Equal(stance.WheelsY, y, 0.001);
        }
    }

    [Fact]
    public void LightingPresets_ExposeExpectedElevationsAndClocks()
    {
        GalleryLightingPresetInfo midday = GalleryShowcaseModel.GetLightingPreset(GalleryTimePreset.Midday);
        GalleryLightingPresetInfo dusk = GalleryShowcaseModel.GetLightingPreset(GalleryTimePreset.Dusk);
        GalleryLightingPresetInfo night = GalleryShowcaseModel.GetLightingPreset(GalleryTimePreset.Night);

        Assert.Equal(42.0f, midday.SunElevationDeg);
        Assert.Equal("12:00", midday.ClockLabel);
        Assert.Equal("midday", midday.CliKey);

        Assert.Equal(2.0f, dusk.SunElevationDeg);
        Assert.Equal("18:45", dusk.ClockLabel);
        Assert.Equal("dusk", dusk.CliKey);

        Assert.Equal(-10.0f, night.SunElevationDeg);
        Assert.Equal("23:30", night.ClockLabel);
        Assert.Equal("night", night.CliKey);
        Assert.True(night.MoonElevationDeg > 0.0f);
        Assert.InRange(night.MoonIllumination, 0.5f, 1.0f);
    }

    [Theory]
    [InlineData("midday", GalleryTimePreset.Midday, true)]
    [InlineData("MIDDAY", GalleryTimePreset.Midday, true)]
    [InlineData("day", GalleryTimePreset.Midday, true)]
    [InlineData("noon", GalleryTimePreset.Midday, true)]
    [InlineData("dusk", GalleryTimePreset.Dusk, true)]
    [InlineData("  Dusk  ", GalleryTimePreset.Dusk, true)]
    [InlineData("golden-hour", GalleryTimePreset.Dusk, true)]
    [InlineData("night", GalleryTimePreset.Night, true)]
    [InlineData("NIGHT", GalleryTimePreset.Night, true)]
    [InlineData(null, GalleryTimePreset.Midday, false)]
    [InlineData("", GalleryTimePreset.Midday, false)]
    [InlineData("invalid-time", GalleryTimePreset.Midday, false)]
    public void CliTimePresetParsing_HandlesValidAndFallbackValues(
        string? input, GalleryTimePreset expected, bool expectedOk)
    {
        bool ok = GalleryShowcaseModel.TryParseTimePreset(input, out GalleryTimePreset parsed);
        Assert.Equal(expectedOk, ok);
        Assert.Equal(expected, parsed);
        Assert.Equal(expected, GalleryShowcaseModel.ParseTimePresetOrDefault(input));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void EvaluateDemoState_IsDeterministicFiniteSmoothAndBounded(bool isJet)
    {
        GalleryDemoState prev = GalleryShowcaseModel.EvaluateDemoState(0.0, isJet);
        double minAileron = prev.Aileron;
        double maxAileron = prev.Aileron;
        double minElevator = prev.Elevator;
        double maxElevator = prev.Elevator;
        double minRudder = prev.Rudder;
        double maxRudder = prev.Rudder;

        const double dt = 0.05;
        for (int i = 1; i <= 400; i++)
        {
            double t = i * dt;
            GalleryDemoState s = GalleryShowcaseModel.EvaluateDemoState(t, isJet);
            GalleryDemoState repeat = GalleryShowcaseModel.EvaluateDemoState(t, isJet);
            Assert.Equal(s, repeat);

            Assert.True(double.IsFinite(s.Rpm));
            Assert.True(double.IsFinite(s.Throttle));
            Assert.True(double.IsFinite(s.Aileron));
            Assert.True(double.IsFinite(s.Elevator));
            Assert.True(double.IsFinite(s.Rudder));
            Assert.True(double.IsFinite(s.Radiator));

            if (isJet)
            {
                Assert.InRange(s.Rpm, 5500.0, 8500.0);
            }
            else
            {
                Assert.InRange(s.Rpm, 1500.0, 2600.0);
            }

            Assert.InRange(s.Throttle, 0.0, 1.0);
            Assert.InRange(s.Aileron, -1.0, 1.0);
            Assert.InRange(s.Elevator, -1.0, 1.0);
            Assert.InRange(s.Rudder, -1.0, 1.0);
            Assert.InRange(s.Radiator, 0.0, 1.0);

            // Smoothness: no discontinuous jumps over a 50 ms step.
            Assert.True(System.Math.Abs(s.Aileron - prev.Aileron) < 0.15);
            Assert.True(System.Math.Abs(s.Elevator - prev.Elevator) < 0.15);
            Assert.True(System.Math.Abs(s.Rudder - prev.Rudder) < 0.15);
            Assert.True(System.Math.Abs(s.Radiator - prev.Radiator) < 0.10);

            minAileron = System.Math.Min(minAileron, s.Aileron);
            maxAileron = System.Math.Max(maxAileron, s.Aileron);
            minElevator = System.Math.Min(minElevator, s.Elevator);
            maxElevator = System.Math.Max(maxElevator, s.Elevator);
            minRudder = System.Math.Min(minRudder, s.Rudder);
            maxRudder = System.Math.Max(maxRudder, s.Rudder);
            prev = s;
        }

        // Control surfaces actively sweep both positive and negative ranges.
        Assert.True(minAileron < -0.5 && maxAileron > 0.5);
        Assert.True(minElevator < -0.5 && maxElevator > 0.5);
        Assert.True(minRudder < -0.5 && maxRudder > 0.5);

        // Non-finite inputs sanitize safely.
        GalleryDemoState nanState = GalleryShowcaseModel.EvaluateDemoState(double.NaN, isJet);
        Assert.True(double.IsFinite(nanState.Rpm));
        Assert.InRange(nanState.Aileron, -1.0, 1.0);
    }

    [Fact]
    public void EvaluateDemoState_AndCameraHelpers_AllocateZeroBytes()
    {
        // Warm up JIT cleanly before measuring steady-state allocations.
        _ = GalleryShowcaseModel.EvaluateDemoState(1.25, false);
        _ = GalleryShowcaseModel.EvaluateDemoState(1.25, true);
        _ = GalleryShowcaseModel.ComputeGearRetractLiftMeters(0.5);
        _ = GalleryShowcaseModel.ComputeGroundedBaseY(-2.0f);
        _ = GalleryShowcaseModel.ClampCockpitLookDegrees(30.0f, 15.0f);
        _ = GalleryShowcaseModel.ClampCockpitFovDegrees(68.0f);

        double sink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                double t = i * 0.016;
                GalleryDemoState piston = GalleryShowcaseModel.EvaluateDemoState(t, isJet: false);
                GalleryDemoState jet = GalleryShowcaseModel.EvaluateDemoState(t, isJet: true);
                float lift = GalleryShowcaseModel.ComputeGearRetractLiftMeters(i / 200.0);
                float baseY = GalleryShowcaseModel.ComputeGroundedBaseY(-1.5f - i * 0.005f);
                (float y, float p) = GalleryShowcaseModel.ClampCockpitLookDegrees(i - 100.0f, i * 0.25f);
                float fov = GalleryShowcaseModel.ClampCockpitFovDegrees(50.0f + i * 0.1f);
                sink += piston.Rpm + jet.Rpm + lift + baseY + y + p + fov;
            }
        });

        Assert.True(double.IsFinite(sink));
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void GearRetractLift_AndCockpitLookClamps_RespectBounds()
    {
        Assert.Equal(0.0f, GalleryShowcaseModel.ComputeGearRetractLiftMeters(1.0));
        Assert.Equal(GalleryShowcaseModel.GearRetractLiftMeters, GalleryShowcaseModel.ComputeGearRetractLiftMeters(0.0), 4);
        float midLift = GalleryShowcaseModel.ComputeGearRetractLiftMeters(0.5);
        Assert.Equal(GalleryShowcaseModel.GearRetractLiftMeters * 0.5f, midLift, 4);

        (float yMax, float pMax) = GalleryShowcaseModel.ClampCockpitLookDegrees(220.0f, 120.0f);
        Assert.Equal(145.0f, yMax);
        Assert.Equal(75.0f, pMax);

        (float yMin, float pMin) = GalleryShowcaseModel.ClampCockpitLookDegrees(-200.0f, -90.0f);
        Assert.Equal(-145.0f, yMin);
        Assert.Equal(-45.0f, pMin);

        Assert.Equal(35.0f, GalleryShowcaseModel.ClampCockpitFovDegrees(10.0f));
        Assert.Equal(95.0f, GalleryShowcaseModel.ClampCockpitFovDegrees(150.0f));
        Assert.Equal(72.0f, GalleryShowcaseModel.ClampCockpitFovDegrees(float.NaN));

        // Pad-top grounding seats the lowest visible LOD0 vertex flush on the +0.12 m concrete pad.
        Assert.Equal(0.12f, GalleryShowcaseModel.PadTopElevationMeters, 5);
        Assert.Equal(3.02f, GalleryShowcaseModel.ComputeGroundedBaseY(-2.90f), 4);
        Assert.Equal(1.958f, GalleryShowcaseModel.ComputeGroundedBaseY(-1.838f), 4);
        Assert.Equal(0.12f, GalleryShowcaseModel.ComputeGroundedBaseY(float.NaN), 5);
    }

    [Fact]
    public void FormatAircraftSpecCard_SucceedsForAll26ShippedAircraft()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        string[] jsonFiles = Directory.GetDirectories(aircraftRoot)
            .Select(dir => Path.Combine(dir, "aircraft.json"))
            .Where(File.Exists)
            .OrderBy(path => path, StringComparer.Ordinal)
            .ToArray();

        Assert.Equal(60, jsonFiles.Length);

        int jetCount = 0;
        int rocketCount = 0;
        int pistonCount = 0;
        foreach (string jsonPath in jsonFiles)
        {
            string json = File.ReadAllText(jsonPath);
            AircraftDefinition def = AircraftLoader.Parse(json);
            GalleryAircraftSpecCard card = GalleryShowcaseModel.FormatAircraftSpecCard(def);
            GalleryAircraftSpecCard fromJson = GalleryShowcaseModel.ParseAndFormatAircraftSpecCard(json);
            Assert.Equal(card, fromJson);

            Assert.False(string.IsNullOrWhiteSpace(card.Id), jsonPath);
            Assert.False(string.IsNullOrWhiteSpace(card.DisplayName), jsonPath);
            Assert.False(string.IsNullOrWhiteSpace(card.Nation), jsonPath);
            Assert.InRange(card.EngineCount, 1, 4);
            Assert.True(card.PowerplantType is "Piston" or "Turbojet" or "Rocket", $"{card.Id}: {card.PowerplantType}");
            Assert.True(card.WingSpanM > 6.5 && card.WingSpanM < 40.0, $"{card.Id}: span={card.WingSpanM}");
            Assert.True(card.LoadedMassKg > 450.0 && card.LoadedMassKg < 40000.0, $"{card.Id}: mass={card.LoadedMassKg}");
            Assert.False(string.IsNullOrWhiteSpace(card.ArmamentSummary), jsonPath);

            string formatted = card.FormatCardText();
            Assert.Contains(card.DisplayName, formatted);
            Assert.Contains(card.PowerplantType, formatted);
            Assert.Contains(card.ArmamentSummary, formatted);

            if (card.PowerplantType == "Rocket")
            {
                rocketCount++;
            }
            else if (card.IsJet)
            {
                jetCount++;
            }
            else
            {
                pistonCount++;
            }

            // Spot-check key representative aircraft across nations, engine counts, and armament.
            switch (card.Id)
            {
                case "p51d-25":
                    Assert.Equal("USAAF (United States)", card.Nation);
                    Assert.Equal(1, card.EngineCount);
                    Assert.Equal("Piston", card.PowerplantType);
                    Assert.Equal(6, card.WeaponBarrels);
                    Assert.Contains("6x .50 cal M2", card.ArmamentSummary);
                    break;
                case "lancaster-b1":
                    Assert.Equal("RAF (United Kingdom)", card.Nation);
                    Assert.Equal(4, card.EngineCount);
                    Assert.Equal("Piston", card.PowerplantType);
                    Assert.Equal(0, card.WeaponBarrels);
                    break;
                case "me262-a1a":
                    Assert.Equal("Luftwaffe (Germany)", card.Nation);
                    Assert.Equal(2, card.EngineCount);
                    Assert.Equal("Turbojet", card.PowerplantType);
                    Assert.Equal(4, card.WeaponBarrels);
                    Assert.Contains("4x 30 mm MK 108", card.ArmamentSummary);
                    break;
                case "bf110-g4":
                    Assert.Equal("Luftwaffe (Germany)", card.Nation);
                    Assert.Equal(2, card.EngineCount);
                    Assert.Equal(4, card.WeaponBarrels);
                    Assert.Contains("20 mm MG 151/20", card.ArmamentSummary);
                    Assert.Contains("30 mm MK 108", card.ArmamentSummary);
                    break;
                case "spitfire-mk9":
                    Assert.Equal("RAF (United Kingdom)", card.Nation);
                    Assert.Equal(1, card.EngineCount);
                    Assert.Equal(4, card.WeaponBarrels);
                    Assert.Contains("2x 20 mm Hispano Mk II", card.ArmamentSummary);
                    Assert.Contains("2x .50 cal M2", card.ArmamentSummary);
                    break;
            }
        }

        Assert.Equal(3, jetCount);
        Assert.Equal(1, rocketCount);
        Assert.Equal(56, pistonCount);
    }
}
