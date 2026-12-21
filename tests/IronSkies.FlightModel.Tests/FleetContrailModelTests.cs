using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public sealed class FleetContrailModelTests
{
    private static readonly string[] RepresentativeTypes =
    {
        "spitfire-mk9",
        "b26b",
        "mosquito-fb6",
        "b17g",
        "lancaster-b1",
        "me262-a1a",
        "ar234-b2",
        "ju52-3m",
    };

    [Fact]
    public void All26AircraftTypes_ProduceValidSymmetricAnchorsAndEngineCounts()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        string[] dirs = Directory.GetDirectories(aircraftRoot);
        Array.Sort(dirs, StringComparer.Ordinal);

        int loaded = 0;
        foreach (string dir in dirs)
        {
            if (!File.Exists(Path.Combine(dir, "aircraft.json")))
            {
                continue;
            }

            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            loaded++;

            FleetEmitterAnchorsBody anchors = FleetContrailModel.ComputeEmitterAnchorsBody(def);
            Assert.True(anchors.LeftWingtip.IsFinite);
            Assert.True(anchors.RightWingtip.IsFinite);
            Assert.Equal(-def.WingSpanM * 0.5, anchors.LeftWingtip.Y, precision: 6);
            Assert.Equal(def.WingSpanM * 0.5, anchors.RightWingtip.Y, precision: 6);
            Assert.Equal(anchors.LeftWingtip.X, anchors.RightWingtip.X, precision: 6);
            Assert.Equal(anchors.LeftWingtip.Z, anchors.RightWingtip.Z, precision: 6);

            int expectedEngines = def.Engines.Length == 0 ? 1 : def.Engines.Length;
            Assert.Equal(expectedEngines, anchors.EngineCount);
            Assert.InRange(anchors.EngineCount, 1, 4);

            for (int e = 0; e < anchors.EngineCount; e++)
            {
                Vec3 exhaust = anchors.GetEngineExhaust(e);
                Assert.True(exhaust.IsFinite);
            }

            double widthScale = FleetContrailModel.ComputeContrailWidthScale(def);
            Assert.InRange(widthScale, 0.85, 1.45);
        }

        Assert.Equal(29, loaded);
    }

    [Theory]
    [InlineData("spitfire-mk9", 1, false)]
    [InlineData("b26b", 2, false)]
    [InlineData("mosquito-fb6", 2, false)]
    [InlineData("b17g", 4, false)]
    [InlineData("lancaster-b1", 4, false)]
    [InlineData("me262-a1a", 2, true)]
    public void RepresentativeTypes_ContrailOnlyAboveSchmidtApplemanThreshold(
        string aircraftId, int expectedEngines, bool isJet)
    {
        AircraftDefinition def = Load(aircraftId);
        double calmRh = FleetContrailModel.EstimateHumidity(80.0, "calm");
        double humidRh = FleetContrailModel.EstimateHumidity(9.0, "stormy");

        Span<double> rpms = stackalloc double[4];
        Span<double> powers = stackalloc double[4];
        Span<bool> inactive = stackalloc bool[4];
        for (int i = 0; i < expectedEngines; i++)
        {
            rpms[i] = isJet ? 8200.0 : 2400.0;
            powers[i] = isJet ? 0.0 : 850_000.0;
            inactive[i] = false;
        }

        // Low altitude (500 m) in both clear and humid air -> strictly zero contrails.
        var lowClear = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(500.0, 120.0, 1.0, 8_800.0, def.MassKg, 0.0, false, calmRh),
            rpms, powers, inactive);
        var lowHumid = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(500.0, 120.0, 1.0, 8_800.0, def.MassKg, 0.0, false, humidRh),
            rpms, powers, inactive);
        Assert.Equal(expectedEngines, lowClear.EngineCount);
        Assert.Equal(0.0, lowClear.MaxContrailIntensity);
        Assert.Equal(0.0, lowHumid.MaxContrailIntensity);

        // 7,000 m threshold: clear dry air is still below onset (except humid air triggers contrails).
        var thresholdClear = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(7000.0, 115.0, 1.0, 3_800.0, def.MassKg, 0.0, false, calmRh),
            rpms, powers, inactive);
        var thresholdHumid = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(7000.0, 115.0, 1.0, 3_800.0, def.MassKg, 0.0, false, humidRh),
            rpms, powers, inactive);
        Assert.Equal(0.0, thresholdClear.MaxContrailIntensity);
        for (int i = 0; i < expectedEngines; i++)
        {
            Assert.True(thresholdHumid.GetEngineIntensity(i) > 0.25,
                $"{aircraftId} engine {i} should contrail at 7,000 m in humid air.");
        }

        // High altitude (8,800 m): strong contrails on every active engine in both clear & humid air.
        var highClear = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(8800.0, 125.0, 1.0, 3_600.0, def.MassKg, 0.0, false, calmRh),
            rpms, powers, inactive);
        var highHumid = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(8800.0, 125.0, 1.0, 3_600.0, def.MassKg, 0.0, false, humidRh),
            rpms, powers, inactive);
        for (int i = 0; i < expectedEngines; i++)
        {
            Assert.True(highClear.GetEngineIntensity(i) > 0.85,
                $"{aircraftId} engine {i} should contrail strongly at 8,800 m in clear air.");
            Assert.True(highHumid.GetEngineIntensity(i) >= highClear.GetEngineIntensity(i));
        }

        // On ground at freezing temp -> strictly zero contrails and zero vortices.
        var onGround = FleetContrailModel.Evaluate(
            def,
            new FleetCondensationInput(8800.0, 40.0, 1.0, 400.0, def.MassKg, 0.0, true, humidRh),
            rpms, powers, inactive);
        Assert.Equal(0.0, onGround.MaxContrailIntensity);
        Assert.Equal(0.0, onGround.WingtipVortexIntensity);
    }

    [Fact]
    public void PerEngineFailureOrFlameout_StopsOnlyAffectedEngineContrail()
    {
        AircraftDefinition b17 = Load("b17g");
        Span<double> b17Rpms = stackalloc double[] { 2350.0, 0.0, 2350.0, 2350.0 };
        Span<double> b17Powers = stackalloc double[] { 780_000.0, 0.0, 780_000.0, 780_000.0 };
        Span<bool> b17Inactive = stackalloc bool[] { false, true, false, false };

        var b17State = FleetContrailModel.Evaluate(
            b17,
            new FleetCondensationInput(8500.0, 95.0, 1.0, 2_200.0, b17.MassKg, 0.0, false, 0.65),
            b17Rpms, b17Powers, b17Inactive);
        Assert.True(b17State.GetEngineIntensity(0) > 0.7);
        Assert.Equal(0.0, b17State.GetEngineIntensity(1));
        Assert.True(b17State.GetEngineIntensity(2) > 0.7);
        Assert.True(b17State.GetEngineIntensity(3) > 0.7);

        // Jet flame-out on port Jumo 004B (PowerWatts == 0 for both engines on Me 262).
        AircraftDefinition me262 = Load("me262-a1a");
        Span<double> jetRpms = stackalloc double[] { 1200.0, 8400.0 };
        Span<double> jetPowers = stackalloc double[] { 0.0, 0.0 };
        Span<bool> jetInactive = stackalloc bool[] { true, false };

        var jetState = FleetContrailModel.Evaluate(
            me262,
            new FleetCondensationInput(8500.0, 210.0, 1.0, 10_500.0, me262.MassKg, 0.0, false, 0.60),
            jetRpms, jetPowers, jetInactive);
        Assert.Equal(0.0, jetState.GetEngineIntensity(0));
        Assert.True(jetState.GetEngineIntensity(1) > 0.8);
    }

    [Fact]
    public void WingtipVortices_RespondToLoadFactorLiftCoefficientAndHumidity()
    {
        AircraftDefinition spitfire = Load("spitfire-mk9");
        AircraftDefinition b17 = Load("b17g");
        AircraftDefinition me262 = Load("me262-a1a");
        Span<double> rpms = stackalloc double[] { 2600.0, 2600.0, 2600.0, 2600.0 };
        Span<double> powers = stackalloc double[] { 900_000.0, 900_000.0, 900_000.0, 900_000.0 };
        Span<bool> inactive = stackalloc bool[] { false, false, false, false };

        // 1 G level cruise -> strictly zero vortices for fighters and bombers alike.
        var levelSpit = FleetContrailModel.Evaluate(
            spitfire,
            new FleetCondensationInput(1200.0, 130.0, 1.0, 9_200.0, spitfire.MassKg, 0.0, false, 0.78),
            rpms, powers, inactive);
        var levelB17 = FleetContrailModel.Evaluate(
            b17,
            new FleetCondensationInput(1800.0, 95.0, 1.0, 4_600.0, b17.MassKg, 0.0, false, 0.78),
            rpms, powers, inactive);
        Assert.Equal(0.0, levelSpit.WingtipVortexIntensity);
        Assert.Equal(0.0, levelB17.WingtipVortexIntensity);

        // High-G banked fighter turn in humid vs clear air.
        var clearTurn = FleetContrailModel.Evaluate(
            spitfire,
            new FleetCondensationInput(900.0, 135.0, 4.8, 10_200.0, spitfire.MassKg, 1.15, false, 0.52),
            rpms, powers, inactive);
        var humidTurn = FleetContrailModel.Evaluate(
            spitfire,
            new FleetCondensationInput(900.0, 135.0, 4.8, 10_200.0, spitfire.MassKg, 1.15, false, 0.88),
            rpms, powers, inactive);
        Assert.True(clearTurn.WingtipVortexIntensity > 0.25);
        Assert.True(humidTurn.WingtipVortexIntensity > clearTurn.WingtipVortexIntensity);

        // High-CL bomber turn at moderate G (2.4 G, high CL from heavy wing loading).
        var bomberBank = FleetContrailModel.Evaluate(
            b17,
            new FleetCondensationInput(1500.0, 88.0, 2.4, 4_000.0, b17.MassKg, 0.95, false, 0.84),
            rpms, powers, inactive);
        Assert.True(bomberBank.LiftCoefficient > 1.0);
        Assert.True(bomberBank.WingtipVortexIntensity > 0.20);

        // Jet high-G turn at 1,500 m.
        Span<double> jetRpms = stackalloc double[] { 8500.0, 8500.0 };
        Span<double> jetPowers = stackalloc double[] { 0.0, 0.0 };
        var jetTurn = FleetContrailModel.Evaluate(
            me262,
            new FleetCondensationInput(1500.0, 200.0, 5.2, 21_000.0, me262.MassKg, 1.25, false, 0.72),
            jetRpms, jetPowers, inactive);
        Assert.True(jetTurn.WingtipVortexIntensity > 0.55);
    }

    [Fact]
    public void Evaluation_IsBitExactDeterministicAndZeroAllocation()
    {
        var defs = new AircraftDefinition[RepresentativeTypes.Length];
        for (int i = 0; i < RepresentativeTypes.Length; i++)
        {
            defs[i] = Load(RepresentativeTypes[i]);
        }

        var preset = new WeatherPreset(
            "test-humid",
            8.0, 250.0, 0.143, 300.0, 0.2, 150.0, 0.02,
            visibilityKm: 18.0, hazeTopM: 2200.0, surfaceTemperatureOffsetC: -4.0);

        Span<double> rpms = stackalloc double[] { 2500.0, 2500.0, 2500.0, 2500.0 };
        Span<double> powers = stackalloc double[] { 900_000.0, 900_000.0, 900_000.0, 900_000.0 };
        Span<bool> inactive = stackalloc bool[] { false, false, false, false };

        var input = new FleetCondensationInput(8200.0, 125.0, 2.8, 3_600.0, 24_000.0, 0.75, false, 0.78);
        FleetContrailState first = FleetContrailModel.Evaluate(defs[3], in input, rpms, powers, inactive);
        FleetContrailState second = FleetContrailModel.Evaluate(defs[3], in input, rpms, powers, inactive);
        Assert.Equal(first, second);

        // Warm up JIT before probing allocations.
        double[] pRpmArr = { 2400.0, 2400.0, 2400.0, 2400.0 };
        double[] pPowArr = { 850_000.0, 850_000.0, 850_000.0, 850_000.0 };
        bool[] pOffArr = { false, false, false, false };
        double warmupSink = 0.0;
        for (int i = 0; i < 1_000; i++)
        {
            AircraftDefinition d = defs[i % defs.Length];
            double rh = FleetContrailModel.EstimateHumidity(preset);
            double tempK = FleetContrailModel.ResolveAmbientTemperatureK(7800.0, null, preset.SurfaceTemperatureOffsetC);
            var anchors = FleetContrailModel.ComputeEmitterAnchorsBody(d);
            double wScale = FleetContrailModel.ComputeContrailWidthScale(d);
            var st = FleetContrailModel.Evaluate(
                d,
                new FleetCondensationInput(7800.0, 130.0, 1.0 + (i % 5), 4_500.0, d.MassKg, 0.6, false, rh, tempK),
                pRpmArr, pPowArr, pOffArr);
            warmupSink += st.MaxContrailIntensity + st.WingtipVortexIntensity + anchors.RightWingtip.Y + wScale;
        }
        Assert.True(double.IsFinite(warmupSink));

        double probeSink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            probeSink = 0.0;
            for (int i = 0; i < 5_000; i++)
            {
                AircraftDefinition d = defs[i % defs.Length];
                double rh = FleetContrailModel.EstimateHumidity(preset);
                double tempK = FleetContrailModel.ResolveAmbientTemperatureK(
                    500.0 + (i % 9000), null, preset.SurfaceTemperatureOffsetC);
                var anchors = FleetContrailModel.ComputeEmitterAnchorsBody(d);
                double wScale = FleetContrailModel.ComputeContrailWidthScale(d);
                var st = FleetContrailModel.Evaluate(
                    d,
                    new FleetCondensationInput(
                        500.0 + (i % 9000), 125.0, 1.0 + (i % 6), 5_500.0, d.MassKg, 0.7, false, rh, tempK),
                    pRpmArr, pPowArr, pOffArr);
                probeSink += st.MaxContrailIntensity + st.WingtipVortexIntensity + anchors.LeftWingtip.Y + wScale;
            }
        });
        Assert.True(double.IsFinite(probeSink));
        Assert.Equal(0L, allocated);
    }

    private static AircraftDefinition Load(string id) =>
        AircraftLoader.LoadFromDirectory(Path.Combine(AppContext.BaseDirectory, "aircraft", id));
}
