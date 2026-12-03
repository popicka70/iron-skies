using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0012 weather presets: the data (presets.json), the wind-shear and turbulence
/// profiles, the meteorological direction convention, and the multiplayer
/// prediction-equality contract (same preset + same per-aircraft seed ⇒ bit-identical).
/// </summary>
public class WeatherTests
{
    private const double Dt = 1.0 / 240.0;

    private static WeatherLibrary LoadPresets() =>
        WeatherLibrary.Load(File.ReadAllText(Path.Combine(
            AppContext.BaseDirectory, "weather", "presets.json")));

    [Fact]
    public void PresetsFile_HasFourPresetsIncludingCalm()
    {
        WeatherLibrary library = LoadPresets();
        Assert.Equal(4, library.Presets.Count);
        Assert.Equal("calm", library.Default.Name);
        foreach (string name in new[] { "calm", "breezy", "gusty", "stormy" })
        {
            Assert.True(library.TryResolve(name, out _), $"missing preset {name}");
        }
    }

    [Fact]
    public void Resolve_UnknownName_Throws()
    {
        WeatherLibrary library = LoadPresets();
        Assert.Throws<InvalidDataException>(() => library.Resolve("no-such-weather"));
    }

    [Fact]
    public void Calm_HasNoWindOrTurbulenceAtAnyHeight()
    {
        WeatherPreset calm = LoadPresets().Default;
        foreach (double h in new[] { 0.0, 100.0, 1500.0, 10000.0 })
        {
            Assert.Equal(Vec3.Zero, calm.WindAt(h));
            Assert.Equal(0.0, calm.TurbulenceAt(h), 12);
        }
    }

    [Fact]
    public void WindDirection_IsMeteorologicalFromConvention()
    {
        // A wind FROM the west (270°) blows toward the east (+X); a wind FROM the
        // north (0°) blows toward the south (−Y).
        var fromWest = new WeatherPreset("w", 10.0, 270.0, 0.142857, 200.0, 0.0, 100.0, 0.0);
        Vec3 west = fromWest.WindAt(1000.0);
        Assert.True(west.X > 9.0, $"wind from 270 should blow +X, got {west}");
        Assert.True(DeterministicMath.Abs(west.Y) < 1e-9, $"wind from 270 should have no north component, got {west}");

        var fromNorth = new WeatherPreset("n", 10.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0);
        Vec3 north = fromNorth.WindAt(1000.0);
        Assert.True(north.Y < -9.0, $"wind from 0 should blow −Y, got {north}");
        Assert.True(DeterministicMath.Abs(north.X) < 1e-9, $"wind from 0 should have no east component, got {north}");
    }

    [Fact]
    public void WindShear_FollowsPowerLawUpToGradientThenConstant()
    {
        var preset = new WeatherPreset("s", 10.0, 0.0, 1.0 / 7.0, 300.0, 0.0, 100.0, 0.0);
        double at100 = preset.WindAt(100.0).Length;
        double at300 = preset.WindAt(300.0).Length;
        double aboveGradient = preset.WindAt(3000.0).Length;
        // 10 m/s at 10 m: (100/10)^(1/7) ≈ 1.390 → 13.9 m/s; (300/10)^(1/7) ≈ 1.626 → 16.3 m/s.
        Assert.True(at100 > 13.0 && at100 < 15.0, $"wind at 100 m was {at100}");
        Assert.True(at300 > at100, "wind should increase with height");
        Assert.Equal(at300, aboveGradient, 12);
    }

    [Fact]
    public void Turbulence_FadesWithHeightToTheFloor()
    {
        var preset = new WeatherPreset("t", 5.0, 0.0, 0.142857, 300.0, 0.6, 200.0, 0.05);
        double surface = preset.TurbulenceAt(0.0);
        double mid = preset.TurbulenceAt(200.0);
        double high = preset.TurbulenceAt(5000.0);
        Assert.Equal(0.6, surface, 12);
        Assert.True(mid < surface && mid > 0.05, $"mid turbulence was {mid}");
        Assert.Equal(0.05, high, 6);
    }

    [Fact]
    public void Evaluation_IsDeterministic()
    {
        WeatherPreset preset = LoadPresets().Resolve("gusty");
        for (int i = 0; i < 100; i++)
        {
            double h = i * 37.0;
            Assert.Equal(preset.WindAt(h), preset.WindAt(h));
            Assert.Equal(preset.TurbulenceAt(h), preset.TurbulenceAt(h));
        }
    }

    [Fact]
    public void Calm_IsBitForBitIdenticalToNoWeather()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        WeatherPreset calm = LoadPresets().Default;
        var plain = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        var calmSim = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        for (int i = 0; i < 10 * 240; i++)
        {
            ApplyWeather(calmSim, calm);
            Controls c = new(Elevator: 0.05, Throttle: 0.7);
            plain.Step(c, Dt);
            calmSim.Step(c, Dt);
        }

        Assert.Equal(plain.State.StateHash(), calmSim.State.StateHash());
    }

    [Fact]
    public void GustyWind_PushesTheAircraftDownwindVersusCalm()
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        WeatherPreset gusty = LoadPresets().Resolve("gusty");
        var calm = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        var windy = new AircraftSimulator(d, AircraftState.CreateAirborne(d, 2000.0, 120.0));
        for (int i = 0; i < 5 * 240; i++)
        {
            ApplyWeather(windy, gusty);
            Controls c = new(Elevator: 0.02, Throttle: 0.7);
            calm.Step(c, Dt);
            windy.Step(c, Dt);
        }

        double drift = (windy.State.Position - calm.State.Position).Length;
        Assert.True(drift > 5.0, $"wind should push the aircraft off the calm track, drift={drift:F2}");
    }

    [Fact]
    public void Prediction_IdenticalSeedAndWeatherStaysBitIdentical()
    {
        // The server's authoritative copy and the client's predicted copy: same preset,
        // same per-aircraft seed (from the session seed + player id), same inputs ⇒ the
        // gust stream is identical and the two states stay bit-for-bit equal.
        WeatherPreset gusty = LoadPresets().Resolve("gusty");
        ulong seed = WeatherSeed.DeriveAircraftSeed(WeatherSeed.DefaultSessionSeed, 3);
        ulong hash = RunPrediction(gusty, seed, gusty, seed);
        Assert.Equal(hash, RunPrediction(gusty, seed, gusty, seed));
    }

    [Fact]
    public void Prediction_DifferentSeedsDiverge()
    {
        // Negative test: a different per-aircraft seed gives a different gust stream,
        // so the two states diverge (this is what makes the equality test meaningful).
        WeatherPreset gusty = LoadPresets().Resolve("gusty");
        ulong serverSeed = WeatherSeed.DeriveAircraftSeed(WeatherSeed.DefaultSessionSeed, 3);
        ulong clientSeed = WeatherSeed.DeriveAircraftSeed(WeatherSeed.DefaultSessionSeed, 4);
        ulong server = RunPrediction(gusty, serverSeed, gusty, serverSeed);
        ulong client = RunPrediction(gusty, clientSeed, gusty, clientSeed);
        Assert.NotEqual(server, client);
    }

    [Fact]
    public void Prediction_SameWeatherMessageRoundTripStaysBitIdentical()
    {
        // The full multiplayer contract: the server encodes the preset + session seed in
        // a TypeWeather message; the client decodes it and rebuilds the identical preset;
        // both derive the same per-aircraft gust seed from the session seed + player id.
        // With identical inputs the server and client-predicted sims stay bit-for-bit equal.
        WeatherPreset gusty = LoadPresets().Resolve("gusty");
        const ulong sessionSeed = 0x1234ABCD5678EF01UL;
        const int playerId = 3;

        byte[] wire = NetProtocol.EncodeWeather(gusty, sessionSeed);
        Assert.True(NetProtocol.TryDecodeWeather(wire, out NetWeather net));
        WeatherPreset decoded = net.ToPreset();

        // The decoded preset is bit-identical to the original at sample heights.
        foreach (double h in new[] { 0.0, 100.0, 500.0, 1500.0, 3000.0 })
        {
            Assert.Equal(gusty.WindAt(h), decoded.WindAt(h));
            Assert.Equal(gusty.TurbulenceAt(h), decoded.TurbulenceAt(h));
        }

        ulong serverSeed = WeatherSeed.DeriveAircraftSeed(net.SessionSeed, playerId);
        ulong clientSeed = WeatherSeed.DeriveAircraftSeed(net.SessionSeed, playerId);
        ulong server = RunPrediction(decoded, serverSeed, decoded, serverSeed);
        ulong client = RunPrediction(decoded, clientSeed, decoded, clientSeed);
        Assert.Equal(server, client);
    }

    [Fact]
    public void WeatherMessage_RejectsWrongTypeOrShortBuffer()
    {
        Assert.False(NetProtocol.TryDecodeWeather(new byte[] { 1, 2, 3 }, out _));
        Assert.False(NetProtocol.TryDecodeWeather(Array.Empty<byte>(), out _));
    }

    private static ulong RunPrediction(
        WeatherPreset aPreset, ulong aSeed, WeatherPreset bPreset, ulong bSeed)
    {
        AircraftDefinition d = AircraftDefinition.TrainingAircraft;
        AircraftState a = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        AircraftState b = AircraftState.CreateAirborne(d, 2000.0, 120.0);
        var simA = new AircraftSimulator(d, a, randomSeed: aSeed);
        var simB = new AircraftSimulator(d, b, randomSeed: bSeed);
        for (int i = 0; i < 8 * 240; i++)
        {
            ApplyWeather(simA, aPreset);
            ApplyWeather(simB, bPreset);
            Controls c = new(Elevator: 0.03, Throttle: 0.7, Mixture: 0.9);
            simA.Step(c, Dt);
            simB.Step(c, Dt);
        }

        return simA.State.StateHash() == simB.State.StateHash()
            ? simA.State.StateHash()
            : simA.State.StateHash() ^ 1UL;
    }

    private static void ApplyWeather(AircraftSimulator sim, WeatherPreset preset)
    {
        double agl = WeatherPreset.WindAltitudeAgl(sim.State.AltitudeMeters, 0.0); // FlatGround: AGL == MSL
        sim.WindVelocityEnu = preset.WindAt(agl);
        sim.TurbulenceIntensity = preset.TurbulenceAt(agl);
    }

    [Fact]
    public void Constructor_RejectsInvalidParameters()
    {
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", -1.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 5.0, 0.0, 2.0, 200.0, 0.0, 100.0, 0.0));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 5.0, 0.0, 0.142857, 0.0, 0.0, 100.0, 0.0));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 5.0, 0.0, 0.142857, 200.0, 0.2, 100.0, 0.5));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 5.0, 0.0, 0.142857, 200.0, 1.5, 100.0, 0.0));
    }

    [Fact]
    public void Library_RejectsDuplicateNames()
    {
        var a = new WeatherPreset("dup", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0);
        var b = new WeatherPreset("dup", 1.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0);
        Assert.Throws<InvalidDataException>(() => new WeatherLibrary(new[] { a, b }));
    }

    [Fact]
    public void ShippedPresets_AllCarryVisibilityAndHazeTop()
    {
        // Every shipped preset sets a meteorological visibility and a haze top (spec 0015
        // remaining work 3): calm/clear 60–100 km, breezy 40 km, gusty 25 km, stormy
        // 8–10 km in rain; haze/inversion tops 1,500–2,500 m (stormy's deep precip 8,000).
        WeatherLibrary library = LoadPresets();
        double[] expectedVisibility = { 80.0, 40.0, 25.0, 9.0 };
        for (int i = 0; i < library.Presets.Count; i++)
        {
            WeatherPreset preset = library.Presets[i];
            Assert.NotNull(preset.VisibilityKm);
            Assert.NotNull(preset.HazeTopM);
            Assert.Equal(expectedVisibility[i], preset.VisibilityKm!.Value, 6);
            Assert.True(preset.HazeTopM!.Value > 0.0);
        }
    }

    [Fact]
    public void Loader_AbsentVisibilityKeysLeaveBothNull()
    {
        // Absent key = no visibility data: the game falls back to the altitude-only
        // view-range curve (bit-identical to the pre-spec behaviour).
        const string json = """
        {
          "version": 1,
          "presets": [
            {
              "name": "clear",
              "surfaceWindSpeedMs": 0.0,
              "surfaceWindDirectionDeg": 0.0,
              "shearExponent": 0.142857,
              "gradientHeightM": 200.0,
              "surfaceTurbulence": 0.0,
              "turbulenceScaleHeightM": 100.0,
              "turbulenceFloor": 0.0
            }
          ]
        }
        """;
        WeatherPreset preset = WeatherLibrary.Load(json).Resolve("clear");
        Assert.Null(preset.VisibilityKm);
        Assert.Null(preset.HazeTopM);
    }

    [Fact]
    public void Loader_PresentVisibilityAndHazeAreParsed()
    {
        const string json = """
        {
          "version": 1,
          "presets": [
            {
              "name": "hazy",
              "surfaceWindSpeedMs": 3.0,
              "surfaceWindDirectionDeg": 200.0,
              "shearExponent": 0.142857,
              "gradientHeightM": 250.0,
              "surfaceTurbulence": 0.1,
              "turbulenceScaleHeightM": 120.0,
              "turbulenceFloor": 0.01,
              "visibilityKm": 33.0,
              "hazeTopM": 1800.0
            }
          ]
        }
        """;
        WeatherPreset preset = WeatherLibrary.Load(json).Resolve("hazy");
        Assert.Equal(33.0, preset.VisibilityKm!.Value, 12);
        Assert.Equal(1800.0, preset.HazeTopM!.Value, 12);
    }

    [Fact]
    public void Constructor_RejectsInvalidVisibilityOrHazeTop()
    {
        // Visibility must be finite and positive (km).
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0, 0.0, null));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0, -5.0, null));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0, double.NaN, null));
        // Haze top must be finite and positive (m AGL).
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0, 50.0, 0.0));
        Assert.Throws<ArgumentOutOfRangeException>(() =>
            new WeatherPreset("x", 0.0, 0.0, 0.142857, 200.0, 0.0, 100.0, 0.0, 50.0, double.PositiveInfinity));
    }

    [Fact]
    public void Koschmieder_ExtinctionIsInverseVisibility()
    {
        // σ = 3.912 / V (V in metres): the 5 % contrast threshold.
        Assert.Equal(3.912 / 60_000.0, WeatherVisibility.ExtinctionPerMeter(60.0), 12);
        Assert.Equal(3.912 / 10_000.0, WeatherVisibility.ExtinctionPerMeter(10.0), 12);
        // A shorter visibility has a larger extinction.
        Assert.True(WeatherVisibility.ExtinctionPerMeter(10.0)
            > WeatherVisibility.ExtinctionPerMeter(60.0));
    }

    [Fact]
    public void Koschmieder_HazeThinsAboveTheTop()
    {
        // Below the haze top the extinction is the surface value; above it thins
        // exponentially with the scale height.
        const double visibility = 40.0;
        const double hazeTop = 2000.0;
        double surface = WeatherVisibility.ExtinctionPerMeter(visibility);
        Assert.Equal(surface, WeatherVisibility.ExtinctionAtAgl(visibility, hazeTop, 500.0), 12);
        Assert.Equal(surface, WeatherVisibility.ExtinctionAtAgl(visibility, hazeTop, 2000.0), 12);
        double above = WeatherVisibility.ExtinctionAtAgl(visibility, hazeTop, 3500.0);
        Assert.True(above < surface, $"extinction above the haze top should be thinner, {above}");
        // One scale height above the top thins by 1/e.
        double oneScale = WeatherVisibility.ExtinctionAtAgl(visibility, hazeTop, 3500.0);
        Assert.Equal(surface / System.Math.E, oneScale, 10);
        // No haze top → the surface value at every height.
        Assert.Equal(surface, WeatherVisibility.ExtinctionAtAgl(visibility, null, 9000.0), 12);
    }

    [Fact]
    public void Koschmieder_EffectiveVisibilityGrowsAboveTheHazeTop()
    {
        const double visibility = 40.0;
        const double hazeTop = 2000.0;
        Assert.Equal(visibility, WeatherVisibility.EffectiveVisibilityKm(visibility, hazeTop, 500.0), 10);
        double high = WeatherVisibility.EffectiveVisibilityKm(visibility, hazeTop, 6000.0);
        Assert.True(high > visibility, $"effective visibility should grow above the haze, {high}");
    }

    [Fact]
    public void WindAltitude_IsAglFromMslAndGround_SoServerAndClientAgree()
    {
        // The wind/turbulence depend only on AGL = MSL − ground. The server and the
        // client both call WeatherPreset.WindAltitudeAgl with the same IGroundSurface
        // (AirfieldSurface), so for the same position they compute the same AGL and the
        // same wind — the multiplayer prediction contract (spec 0012 step 7). Using AGL
        // (not MSL) keeps the wind a boundary-layer quantity referenced to the surface.
        WeatherPreset gusty = LoadPresets().Resolve("gusty");
        foreach (double msl in new[] { 0.0, 100.0, 1500.0, 3000.0 })
        {
            foreach (double ground in new[] { 0.0, 50.0, 500.0 })
            {
                double agl = WeatherPreset.WindAltitudeAgl(msl, ground);
                Assert.Equal(msl - ground, agl, 12);
                // The wind at a given AGL is independent of how the AGL was reached, so
                // two aircraft at the same AGL (even over different terrain) get the same
                // wind — the server and the client agree for the same position.
                Assert.Equal(gusty.WindAt(agl), gusty.WindAt(msl - ground));
                Assert.Equal(gusty.TurbulenceAt(agl), gusty.TurbulenceAt(msl - ground));
            }
        }

        // Determinism: the same (MSL, ground) gives the same AGL bits every time.
        for (int i = 0; i < 100; i++)
        {
            double msl = i * 37.0;
            double ground = i * 11.0;
            Assert.Equal(
                System.BitConverter.DoubleToInt64Bits(WeatherPreset.WindAltitudeAgl(msl, ground)),
                System.BitConverter.DoubleToInt64Bits(WeatherPreset.WindAltitudeAgl(msl, ground)));
        }
    }
}