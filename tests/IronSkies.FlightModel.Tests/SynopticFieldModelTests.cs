using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0058 Phase 4 tests: deterministic cyclonic (CCW) / anticyclonic (CW) rotating
/// wind fields, comma-cloud spiral &amp; dry-slot contrast, zero-alloc evaluation, pure-double
/// determinism, and bit-identical <see cref="NetProtocol"/> round-trip parity.
/// </summary>
public sealed class SynopticFieldModelTests
{
    private static string WeatherRootDir => Path.Combine(AppContext.BaseDirectory, "weather");

    private static WeatherLoadResult LoadFullLibrary() =>
        WeatherPresetLoader.EnsureFallbackPreset(WeatherPresetLoader.LoadFromSources(new[]
        {
            WeatherPresetSource.FromFile(Path.Combine(WeatherRootDir, "presets.json"), allowOverride: true),
            WeatherPresetSource.FromDirectory(Path.Combine(WeatherRootDir, "presets"), allowOverride: true),
            WeatherPresetSource.FromDirectory(Path.Combine(WeatherRootDir, "presets", "monthly"), allowOverride: true),
        }));

    [Fact]
    public void CycloneAndAnticyclone_RotateCcwForLowAndCwForHighInNorthernHemisphere()
    {
        var lowOnly = new[]
        {
            new SynopticSystem(
                SynopticSystemKind.Low,
                CenterLatDeg: 50.0,
                CenterLonDeg: 0.0,
                CentralPressureHpa: 976.0,
                CoreRadiusKm: 250.0,
                OuterRadiusKm: 1_300.0,
                MaxTangentialWindMs: 20.0,
                SpiralTightness: 2.1,
                ColdFrontHeadingDeg: 215.0,
                WarmFrontHeadingDeg: 110.0,
                OccludedSpanRad: 1.8,
                CloudIntensity: 0.95,
                PrecipIntensity: 0.9,
                ThunderstormActivity: 0.5,
                PhaseRad: 0.0),
        };

        // Sample N/E/S/W ~300 km from Low center: CCW tangential flow + slight inward convergence.
        SynopticFieldSample east = SynopticFieldModel.EvaluateAt(lowOnly, 50.0, 4.2, 0.0);
        SynopticFieldSample north = SynopticFieldModel.EvaluateAt(lowOnly, 52.7, 0.0, 0.0);
        SynopticFieldSample west = SynopticFieldModel.EvaluateAt(lowOnly, 50.0, -4.2, 0.0);
        SynopticFieldSample south = SynopticFieldModel.EvaluateAt(lowOnly, 47.3, 0.0, 0.0);

        Assert.True(east.VortexWindNorthMs > 8.0 && east.VortexWindEastMs < 0.0,
            $"Low east side must blow NNW, got ({east.VortexWindEastMs:F2}, {east.VortexWindNorthMs:F2}).");
        Assert.True(north.VortexWindEastMs < -8.0 && north.VortexWindNorthMs < 0.0,
            $"Low north side must blow WSW, got ({north.VortexWindEastMs:F2}, {north.VortexWindNorthMs:F2}).");
        Assert.True(west.VortexWindNorthMs < -8.0 && west.VortexWindEastMs > 0.0,
            $"Low west side must blow SSE, got ({west.VortexWindEastMs:F2}, {west.VortexWindNorthMs:F2}).");
        Assert.True(south.VortexWindEastMs > 8.0 && south.VortexWindNorthMs > 0.0,
            $"Low south side must blow ENE, got ({south.VortexWindEastMs:F2}, {south.VortexWindNorthMs:F2}).");

        // Pressure rises monotonically outward from the Low eye.
        double pEye = SynopticFieldModel.EvaluateAt(lowOnly, 50.0, 0.0, 0.0).PressureHpa;
        Assert.True(pEye < 982.0 && east.PressureHpa > pEye + 4.0);

        var highOnly = new[]
        {
            new SynopticSystem(
                SynopticSystemKind.High,
                CenterLatDeg: 45.0,
                CenterLonDeg: 10.0,
                CentralPressureHpa: 1032.0,
                CoreRadiusKm: 320.0,
                OuterRadiusKm: 1_350.0,
                MaxTangentialWindMs: 8.0,
                SpiralTightness: 0.0,
                ColdFrontHeadingDeg: 0.0,
                WarmFrontHeadingDeg: 0.0,
                OccludedSpanRad: 0.0,
                CloudIntensity: 0.0,
                PrecipIntensity: 0.0,
                ThunderstormActivity: 0.0,
                PhaseRad: 0.0),
        };

        SynopticFieldSample hEast = SynopticFieldModel.EvaluateAt(highOnly, 45.0, 14.0, 0.0);
        SynopticFieldSample hNorth = SynopticFieldModel.EvaluateAt(highOnly, 47.9, 10.0, 0.0);
        SynopticFieldSample hWest = SynopticFieldModel.EvaluateAt(highOnly, 45.0, 6.0, 0.0);
        SynopticFieldSample hSouth = SynopticFieldModel.EvaluateAt(highOnly, 42.1, 10.0, 0.0);

        // NH High: CW tangential flow + slight outward divergence.
        Assert.True(hEast.VortexWindNorthMs < -2.0 && hEast.VortexWindEastMs > 0.0,
            $"High east side must blow SSE, got ({hEast.VortexWindEastMs:F2}, {hEast.VortexWindNorthMs:F2}).");
        Assert.True(hNorth.VortexWindEastMs > 2.0 && hNorth.VortexWindNorthMs > 0.0,
            $"High north side must blow ENE, got ({hNorth.VortexWindEastMs:F2}, {hNorth.VortexWindNorthMs:F2}).");
        Assert.True(hWest.VortexWindNorthMs > 2.0 && hWest.VortexWindEastMs < 0.0,
            $"High west side must blow NNW, got ({hWest.VortexWindEastMs:F2}, {hWest.VortexWindNorthMs:F2}).");
        Assert.True(hSouth.VortexWindEastMs < -2.0 && hSouth.VortexWindNorthMs < 0.0,
            $"High south side must blow WSW, got ({hSouth.VortexWindEastMs:F2}, {hSouth.VortexWindNorthMs:F2}).");

        double pHighEye = SynopticFieldModel.EvaluateAt(highOnly, 45.0, 10.0, 0.0).PressureHpa;
        Assert.True(pHighEye > 1028.0 && hEast.DrySlotSuppress > 0.35);
    }

    [Fact]
    public void BombCycloneAndOverlordFront_ExhibitAzimuthalSpiralCommaAndDrySlotContrast()
    {
        WeatherLoadResult lib = LoadFullLibrary();
        foreach (string presetName in new[] { "01-atlantic-bomb-cyclone", "06-normandy-overlord-front" })
        {
            WeatherPreset preset = lib.Library.Resolve(presetName);
            SynopticSystem low = preset.SynopticSystems.First(s => s.Kind == SynopticSystemKind.Low);

            double minCloud = 1.0;
            double maxCloud = 0.0;
            double minDrySlot = 1.0;
            double maxDrySlot = 0.0;
            double cosLat = DeterministicMath.Max(0.2, DeterministicMath.Cos(low.CenterLatDeg * DeterministicMath.DegToRad));
            SynopticSystem[] sysArr = preset.SynopticSystems.ToArray();

            for (int deg = 0; deg < 360; deg += 15)
            {
                double rad = deg * DeterministicMath.DegToRad;
                double dLat = 450.0 * DeterministicMath.Sin(rad) / SynopticFieldModel.KmPerDegreeLat;
                double dLon = 450.0 * DeterministicMath.Cos(rad) / (SynopticFieldModel.KmPerDegreeLat * cosLat);
                SynopticFieldSample syn = SynopticFieldModel.EvaluateAt(sysArr, low.CenterLatDeg + dLat, low.CenterLonDeg + dLon, 0.0);

                minCloud = DeterministicMath.Min(minCloud, syn.CommaCloudAdd);
                maxCloud = DeterministicMath.Max(maxCloud, syn.CommaCloudAdd);
                minDrySlot = DeterministicMath.Min(minDrySlot, syn.DrySlotSuppress);
                maxDrySlot = DeterministicMath.Max(maxDrySlot, syn.DrySlotSuppress);
            }

            Assert.True(maxCloud - minCloud >= 0.45,
                $"{presetName} expected strong spiral comma-cloud contrast at r=450 km, got {minCloud:F2}..{maxCloud:F2}.");
            Assert.True(maxDrySlot >= 0.35 && minDrySlot <= 0.15,
                $"{presetName} expected crisp dry slot contrast at r=450 km, got {minDrySlot:F2}..{maxDrySlot:F2}.");
        }
    }

    [Fact]
    public void SynopticPresets_AllocateZeroBytesAndRoundTripBitIdenticallyOverNetProtocol()
    {
        WeatherLoadResult lib = LoadFullLibrary();
        foreach (string presetName in new[] { "01-atlantic-bomb-cyclone", "06-normandy-overlord-front" })
        {
            WeatherPreset preset = lib.Library.Resolve(presetName);
            Assert.NotEmpty(preset.SynopticSystems);

            // Warm-up.
            _ = preset.SampleAt(49.5, -0.5, 1_200.0, 12.0, 0.0);
            _ = preset.SamplePressureHpa(49.5, -0.5, 12.0);

            double sink = 0.0;
            long bytes = AllocationProbe.MinAllocatedBytes(() =>
            {
                for (int i = 0; i < 4_000; i++)
                {
                    double lat = 36.0 + (i % 48) * 0.45;
                    double lon = -8.0 + (i % 64) * 0.52;
                    WeatherSample s = preset.SampleAt(lat, lon, 1_500.0, i * 0.1, 0.0);
                    sink += s.WindSpeedMs + s.TotalCloudCoverage + preset.SamplePressureHpa(lat, lon, i * 0.1);
                }
            });
            Assert.Equal(0L, bytes);
            Assert.True(sink > 0.0);

            byte[] wire = NetProtocol.EncodeWeatherMap(preset, 0x20261220UL);
            Assert.True(NetProtocol.TryDecodeWeatherMap(wire, out NetWeatherMap decoded));
            WeatherPreset rebuilt = decoded.ToPreset();

            Assert.Equal(preset.SynopticSystems.Count, rebuilt.SynopticSystems.Count);
            for (int i = 0; i < preset.SynopticSystems.Count; i++)
            {
                Assert.Equal(preset.SynopticSystems[i], rebuilt.SynopticSystems[i]);
            }

            (double Lat, double Lon)[] probes = { (50.5, -2.5), (49.27, -0.36), (46.0, 8.0), (39.0, 18.0) };
            foreach ((double lat, double lon) in probes)
            {
                WeatherSample a = preset.SampleAt(lat, lon, 1_000.0, 25.0, 0.0);
                WeatherSample b = rebuilt.SampleAt(lat, lon, 1_000.0, 25.0, 0.0);
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.X), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.X));
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.WindVelocityEnu.Y), BitConverter.DoubleToInt64Bits(b.WindVelocityEnu.Y));
                Assert.Equal(BitConverter.DoubleToInt64Bits(a.TotalCloudCoverage), BitConverter.DoubleToInt64Bits(b.TotalCloudCoverage));
                Assert.Equal(
                    BitConverter.DoubleToInt64Bits(preset.SamplePressureHpa(lat, lon, 25.0)),
                    BitConverter.DoubleToInt64Bits(rebuilt.SamplePressureHpa(lat, lon, 25.0)));
            }
        }
    }

    [Fact]
    public void SynopticTypes_UsePureDoubleWithZeroFloatOrSystemMath()
    {
        Type[] types =
        {
            typeof(SynopticFieldModel),
            typeof(SynopticSystem),
            typeof(SynopticFieldSample),
            typeof(SynopticSystemKind),
            typeof(SynopticFrontKind),
        };

        foreach (Type t in types)
        {
            foreach (FieldInfo f in t.GetFields(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static))
            {
                Assert.NotEqual(typeof(float), f.FieldType);
            }

            foreach (MethodInfo m in t.GetMethods(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly))
            {
                Assert.NotEqual(typeof(float), m.ReturnType);
                foreach (ParameterInfo p in m.GetParameters())
                {
                    Assert.NotEqual(typeof(float), p.ParameterType);
                }

                MethodBody? body = m.GetMethodBody();
                if (body is not null)
                {
                    foreach (LocalVariableInfo local in body.LocalVariables)
                    {
                        Assert.NotEqual(typeof(float), local.LocalType);
                    }
                }
            }
        }
    }
}
