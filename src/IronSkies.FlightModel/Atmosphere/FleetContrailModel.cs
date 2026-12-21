using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Atmospheric and aerodynamic inputs for evaluating fleet condensation trails
/// (Schmidt-Appleman exhaust contrails and high-CL/high-G wingtip vortices).
/// </summary>
public readonly record struct FleetCondensationInput(
    double AltitudeMeters,
    double SpeedMs,
    double LoadFactorG,
    double DynamicPressurePa,
    double MassKg,
    double BankAngleRad,
    bool OnGround,
    double RelativeHumidity,
    double AmbientTemperatureK = double.NaN);

/// <summary>
/// Allocation-free condensation intensities (all in [0, 1]) for an aircraft with up to
/// four engines plus wingtip vortices.
/// </summary>
public readonly record struct FleetContrailState(
    double WingtipVortexIntensity,
    double LiftCoefficient,
    double AmbientTemperatureK,
    double RelativeHumidity,
    int EngineCount,
    double Engine0,
    double Engine1,
    double Engine2,
    double Engine3)
{
    public double GetEngineIntensity(int index) => index switch
    {
        0 => Engine0,
        1 => Engine1,
        2 => Engine2,
        3 => Engine3,
        _ => 0.0,
    };

    public double MaxContrailIntensity
    {
        get
        {
            double max = Engine0;
            if (Engine1 > max) max = Engine1;
            if (Engine2 > max) max = Engine2;
            if (Engine3 > max) max = Engine3;
            return max;
        }
    }
}

/// <summary>
/// Body-frame (+X forward, +Y right, +Z down, metres) emitter coordinates derived from
/// <see cref="AircraftDefinition.WingSpanM"/> and <see cref="AircraftDefinition.Engines"/>.
/// </summary>
public readonly record struct FleetEmitterAnchorsBody(
    Vec3 LeftWingtip,
    Vec3 RightWingtip,
    int EngineCount,
    Vec3 EngineExhaust0,
    Vec3 EngineExhaust1,
    Vec3 EngineExhaust2,
    Vec3 EngineExhaust3)
{
    public Vec3 GetEngineExhaust(int index) => index switch
    {
        0 => EngineExhaust0,
        1 => EngineExhaust1,
        2 => EngineExhaust2,
        3 => EngineExhaust3,
        _ => Vec3.Zero,
    };
}

/// <summary>
/// Pure, engine-free, deterministic, allocation-free atmospheric condensation model for
/// all aircraft types (single-, twin-, tri-, and four-engine piston and turbojet).
/// Uses <c>double</c> and <see cref="DeterministicMath"/> exclusively.
/// </summary>
public static class FleetContrailModel
{
    // Schmidt-Appleman condensation thresholds in ISA:
    // 239.40 K (-33.75 C, 7,500 m ISA) onset in calm/dry air;
    // 234.85 K (-38.30 C, 8,200 m ISA) full saturation in calm/dry air.
    public const double BaseContrailOnsetTempK = 239.40;
    public const double BaseContrailFullTempK = 234.85;
    public const double HumidOnsetShiftMaxK = 5.20;
    public const double JetOnsetBoostK = 1.00;
    public const double PistonMinContrailRpm = 400.0;
    public const double PistonMinContrailPowerW = 1_000.0;

    public const double VortexMinSpeedMs = 48.0;
    public const double VortexBaseMaxAltitudeM = 6500.0;
    public const double VortexHumidAltitudeBonusM = 1500.0;
    public const double VortexDryOnsetG = 3.50;
    public const double VortexHumidOnsetG = 2.10;
    public const double VortexRampSpanG = 2.20;
    public const double VortexDryOnsetCl = 1.10;
    public const double VortexHumidOnsetCl = 0.78;
    public const double VortexRampSpanCl = 0.55;

    /// <summary>
    /// Estimates ambient relative humidity in [0, 0.98] from meteorological visibility,
    /// preset name, cloud coverage, and precipitation intensity.
    /// </summary>
    public static double EstimateHumidity(
        double? visibilityKm,
        string? weatherName,
        double cloudCoverage = 0.0,
        double precipitationIntensity = 0.0)
    {
        double baseRh;
        if (visibilityKm is { } vis && double.IsFinite(vis) && vis > 0.0)
        {
            // 80 km (calm) -> 0.52; 40 km -> 0.66; 25 km -> 0.76; 9 km -> 0.92.
            double t = DeterministicMath.Clamp((80.0 - vis) / (80.0 - 9.0), 0.0, 1.0);
            baseRh = 0.52 + 0.40 * t;
        }
        else if (string.Equals(weatherName, "stormy", StringComparison.OrdinalIgnoreCase))
        {
            baseRh = 0.92;
        }
        else if (string.Equals(weatherName, "gusty", StringComparison.OrdinalIgnoreCase))
        {
            baseRh = 0.78;
        }
        else if (string.Equals(weatherName, "breezy", StringComparison.OrdinalIgnoreCase))
        {
            baseRh = 0.66;
        }
        else
        {
            baseRh = 0.52;
        }

        double cloud = SanitizeClamp(cloudCoverage, 0.0, 1.0);
        double precip = SanitizeClamp(precipitationIntensity, 0.0, 1.0);
        if (cloud <= 0.0 && precip <= 0.0)
        {
            return baseRh;
        }

        double boost = DeterministicMath.Clamp(0.22 * cloud + 0.18 * precip, 0.0, 1.0);
        return DeterministicMath.Clamp(baseRh + boost * (1.0 - baseRh), 0.0, 0.98);
    }

    /// <summary>
    /// Estimates ambient relative humidity from a <see cref="WeatherPreset"/> without allocating.
    /// </summary>
    public static double EstimateHumidity(WeatherPreset? preset)
    {
        if (preset is null)
        {
            return 0.52;
        }

        double maxCloud = 0.0;
        var layers = preset.CloudLayers;
        for (int i = 0; i < layers.Count; i++)
        {
            double c = layers[i].Coverage;
            if (c > maxCloud)
            {
                maxCloud = c;
            }
        }

        return EstimateHumidity(
            preset.VisibilityKm,
            preset.Name,
            maxCloud,
            preset.PrecipitationIntensity);
    }

    /// <summary>
    /// Estimates ambient relative humidity from a local <see cref="WeatherSample"/>.
    /// </summary>
    public static double EstimateHumidity(in WeatherSample sample, string? weatherName = null) =>
        EstimateHumidity(
            sample.EffectiveVisibilityKm(),
            weatherName,
            sample.TotalCloudCoverage,
            sample.PrecipitationIntensity);

    /// <summary>
    /// Resolves ambient air temperature (K) at <paramref name="altitudeMeters"/> using
    /// an explicit temperature if provided, or <see cref="Isa.Temperature"/> plus any
    /// surface temperature offset.
    /// </summary>
    public static double ResolveAmbientTemperatureK(
        double altitudeMeters,
        double? explicitTemperatureK = null,
        double surfaceTemperatureOffsetC = 0.0)
    {
        if (explicitTemperatureK is { } t && double.IsFinite(t))
        {
            return DeterministicMath.Max(100.0, t);
        }

        double alt = double.IsFinite(altitudeMeters) ? DeterministicMath.Max(0.0, altitudeMeters) : 0.0;
        double offset = double.IsFinite(surfaceTemperatureOffsetC) ? surfaceTemperatureOffsetC : 0.0;
        return DeterministicMath.Max(100.0, Isa.Temperature(alt) + offset);
    }

    /// <summary>
    /// Derives wingtip vortex and per-engine exhaust contrail anchors in simulation body
    /// coordinates (+X forward, +Y right, +Z down) directly from <paramref name="definition"/>.
    /// </summary>
    public static FleetEmitterAnchorsBody ComputeEmitterAnchorsBody(AircraftDefinition definition)
    {
        double span = double.IsFinite(definition.WingSpanM) && definition.WingSpanM > 0.0
            ? definition.WingSpanM
            : 11.2;
        double halfSpan = span * 0.5;
        double meanChord = double.IsFinite(definition.MeanChordM) && definition.MeanChordM > 0.0
            ? definition.MeanChordM
            : 2.0;
        double fuselageLength = double.IsFinite(definition.FuselageLengthM) && definition.FuselageLengthM > 0.0
            ? definition.FuselageLengthM
            : meanChord * 4.5;

        EngineDefinition[] engines = definition.Engines;
        double wingTipBodyX = -0.15 * meanChord;
        double wingTipBodyZ = 0.0;
        if (engines.Length > 0)
        {
            double sumX = 0.0;
            double sumZ = 0.0;
            int wingEngineCount = 0;
            for (int i = 0; i < engines.Length; i++)
            {
                Vec3 pos = engines[i].PositionBody;
                if (DeterministicMath.Abs(pos.Y) >= 0.35)
                {
                    sumX += pos.X;
                    sumZ += pos.Z;
                    wingEngineCount++;
                }
            }

            if (wingEngineCount > 0)
            {
                wingTipBodyX = sumX / wingEngineCount - 0.80 * meanChord;
                wingTipBodyZ = sumZ / wingEngineCount;
            }
        }

        Vec3 leftTip = new(wingTipBodyX, -halfSpan, wingTipBodyZ);
        Vec3 rightTip = new(wingTipBodyX, halfSpan, wingTipBodyZ);

        if (engines.Length == 0)
        {
            Vec3 singleExhaust = new(-DeterministicMath.Max(4.2, fuselageLength * 0.52), 0.0, -0.25);
            return new FleetEmitterAnchorsBody(
                LeftWingtip: leftTip,
                RightWingtip: rightTip,
                EngineCount: 1,
                EngineExhaust0: singleExhaust,
                EngineExhaust1: Vec3.Zero,
                EngineExhaust2: Vec3.Zero,
                EngineExhaust3: Vec3.Zero);
        }

        Vec3 e0 = ComputeSingleEngineExhaustBody(engines[0], meanChord, fuselageLength);
        Vec3 e1 = engines.Length > 1 ? ComputeSingleEngineExhaustBody(engines[1], meanChord, fuselageLength) : Vec3.Zero;
        Vec3 e2 = engines.Length > 2 ? ComputeSingleEngineExhaustBody(engines[2], meanChord, fuselageLength) : Vec3.Zero;
        Vec3 e3 = engines.Length > 3 ? ComputeSingleEngineExhaustBody(engines[3], meanChord, fuselageLength) : Vec3.Zero;

        return new FleetEmitterAnchorsBody(
            LeftWingtip: leftTip,
            RightWingtip: rightTip,
            EngineCount: engines.Length,
            EngineExhaust0: e0,
            EngineExhaust1: e1,
            EngineExhaust2: e2,
            EngineExhaust3: e3);
    }

    /// <summary>
    /// Computes contrail ribbon width multiplier from aircraft wingspan so heavy bombers
    /// scale naturally relative to single-seat fighters.
    /// </summary>
    public static double ComputeContrailWidthScale(AircraftDefinition definition)
    {
        double span = double.IsFinite(definition.WingSpanM) && definition.WingSpanM > 0.0
            ? definition.WingSpanM
            : 11.2;
        return DeterministicMath.Clamp(span / 16.0, 0.85, 1.45);
    }

    /// <summary>
    /// Evaluates wingtip vortex intensity, derived <c>CL</c>, and per-engine exhaust contrail
    /// intensities without heap allocations.
    /// </summary>
    public static FleetContrailState Evaluate(
        AircraftDefinition definition,
        in FleetCondensationInput input,
        ReadOnlySpan<double> engineRpm,
        ReadOnlySpan<double> enginePowerWatts,
        ReadOnlySpan<bool> engineInactive)
    {
        double alt = double.IsFinite(input.AltitudeMeters) ? DeterministicMath.Max(0.0, input.AltitudeMeters) : 0.0;
        double speed = double.IsFinite(input.SpeedMs) ? DeterministicMath.Max(0.0, input.SpeedMs) : 0.0;
        double absG = double.IsFinite(input.LoadFactorG) ? DeterministicMath.Abs(input.LoadFactorG) : 1.0;
        double rh = SanitizeClamp(input.RelativeHumidity, 0.0, 1.0);
        double tempK = double.IsFinite(input.AmbientTemperatureK)
            ? DeterministicMath.Max(100.0, input.AmbientTemperatureK)
            : Isa.Temperature(alt);

        double qbar = double.IsFinite(input.DynamicPressurePa) && input.DynamicPressurePa > 0.0
            ? input.DynamicPressurePa
            : 0.5 * Isa.Density(alt) * speed * speed;

        double wingArea = double.IsFinite(definition.WingAreaM2) && definition.WingAreaM2 > 0.1
            ? definition.WingAreaM2
            : 22.5;
        double cl = (qbar > 1.0 && double.IsFinite(input.MassKg) && input.MassKg > 1.0)
            ? (absG * input.MassKg * Isa.Gravity) / (qbar * wingArea)
            : 0.0;

        double vortex = ComputeWingtipVortexIntensity(
            alt, speed, absG, cl, input.BankAngleRad, input.OnGround, rh);

        EngineDefinition[] engines = definition.Engines;
        if (engines.Length == 0)
        {
            double rpm0 = engineRpm.Length > 0 ? engineRpm[0] : 0.0;
            double pwr0 = enginePowerWatts.Length > 0 ? enginePowerWatts[0] : 0.0;
            bool off0 = engineInactive.Length > 0 && engineInactive[0];
            double c0 = ComputeEngineContrailIntensity(
                isJet: false,
                idleRpm: definition.IdleRpm,
                maxRpm: definition.MaxRpm,
                rpm: rpm0,
                powerWatts: pwr0,
                inactive: off0,
                onGround: input.OnGround,
                ambientTempK: tempK,
                relativeHumidity: rh);
            return new FleetContrailState(
                WingtipVortexIntensity: vortex,
                LiftCoefficient: cl,
                AmbientTemperatureK: tempK,
                RelativeHumidity: rh,
                EngineCount: 1,
                Engine0: c0,
                Engine1: 0.0,
                Engine2: 0.0,
                Engine3: 0.0);
        }

        double i0 = EvalEngineAt(engines, 0, engineRpm, enginePowerWatts, engineInactive, input.OnGround, tempK, rh);
        double i1 = EvalEngineAt(engines, 1, engineRpm, enginePowerWatts, engineInactive, input.OnGround, tempK, rh);
        double i2 = EvalEngineAt(engines, 2, engineRpm, enginePowerWatts, engineInactive, input.OnGround, tempK, rh);
        double i3 = EvalEngineAt(engines, 3, engineRpm, enginePowerWatts, engineInactive, input.OnGround, tempK, rh);

        return new FleetContrailState(
            WingtipVortexIntensity: vortex,
            LiftCoefficient: cl,
            AmbientTemperatureK: tempK,
            RelativeHumidity: rh,
            EngineCount: engines.Length,
            Engine0: i0,
            Engine1: i1,
            Engine2: i2,
            Engine3: i3);
    }

    /// <summary>
    /// Computes wingtip vortex intensity in [0, 1] from altitude, airspeed, load factor,
    /// lift coefficient <c>CL</c>, bank angle, and ambient humidity.
    /// </summary>
    public static double ComputeWingtipVortexIntensity(
        double altitudeMeters,
        double speedMs,
        double loadFactorG,
        double liftCoefficient,
        double bankAngleRad,
        bool onGround,
        double relativeHumidity)
    {
        if (onGround)
        {
            return 0.0;
        }

        double alt = double.IsFinite(altitudeMeters) ? DeterministicMath.Max(0.0, altitudeMeters) : 0.0;
        double speed = double.IsFinite(speedMs) ? DeterministicMath.Max(0.0, speedMs) : 0.0;
        if (speed < VortexMinSpeedMs)
        {
            return 0.0;
        }

        double rh = SanitizeClamp(relativeHumidity, 0.0, 1.0);
        double maxAlt = VortexBaseMaxAltitudeM + VortexHumidAltitudeBonusM * SmoothRamp(rh, 0.55, 0.92);
        if (alt >= maxAlt)
        {
            return 0.0;
        }

        double absG = double.IsFinite(loadFactorG) ? DeterministicMath.Abs(loadFactorG) : 1.0;
        double cl = double.IsFinite(liftCoefficient) ? DeterministicMath.Max(0.0, liftCoefficient) : 0.0;
        double absBank = double.IsFinite(bankAngleRad) ? DeterministicMath.Abs(bankAngleRad) : 0.0;

        double humidT = DeterministicMath.Clamp((rh - 0.45) / 0.45, 0.0, 1.0);
        double gOnset = VortexDryOnsetG + (VortexHumidOnsetG - VortexDryOnsetG) * humidT;
        double gStrength = absG > gOnset
            ? SmoothRamp(absG, gOnset, gOnset + VortexRampSpanG)
            : 0.0;

        double clOnset = VortexDryOnsetCl + (VortexHumidOnsetCl - VortexDryOnsetCl) * humidT;
        double clStrength = (cl > clOnset && absG > 1.35)
            ? SmoothRamp(cl, clOnset, clOnset + VortexRampSpanCl) * SmoothRamp(absG, 1.35, 2.0)
            : 0.0;

        double combinedStrength = DeterministicMath.Max(gStrength, clStrength * 0.90);
        if (combinedStrength <= 0.0)
        {
            return 0.0;
        }

        double speedScale = SmoothRamp(speed, VortexMinSpeedMs, VortexMinSpeedMs + 40.0);
        double altFade = 1.0 - SmoothRamp(alt, maxAlt - 2000.0, maxAlt);
        double rhBoost = 0.65 + 0.35 * humidT;
        double bankBoost = 1.0 + 0.15 * SmoothRamp(absBank, 0.5, 1.2);
        return DeterministicMath.Clamp(combinedStrength * speedScale * altFade * rhBoost * bankBoost, 0.0, 1.0);
    }

    /// <summary>
    /// Computes Schmidt-Appleman exhaust contrail intensity in [0, 1] for one engine
    /// (supports both piston and turbojet engines).
    /// </summary>
    public static double ComputeEngineContrailIntensity(
        bool isJet,
        double idleRpm,
        double maxRpm,
        double rpm,
        double powerWatts,
        bool inactive,
        bool onGround,
        double ambientTempK,
        double relativeHumidity)
    {
        if (onGround || inactive)
        {
            return 0.0;
        }

        double safeRpm = double.IsFinite(rpm) ? DeterministicMath.Max(0.0, rpm) : 0.0;
        double safePower = double.IsFinite(powerWatts) ? DeterministicMath.Max(0.0, powerWatts) : 0.0;
        double tempK = double.IsFinite(ambientTempK) ? ambientTempK : 288.15;
        double rh = SanitizeClamp(relativeHumidity, 0.0, 1.0);

        double powerFactor;
        if (isJet)
        {
            double minJetRpm = DeterministicMath.Max(200.0, idleRpm * 0.45);
            if (safeRpm <= minJetRpm)
            {
                return 0.0;
            }

            double rpmSpan = DeterministicMath.Max(500.0, maxRpm - minJetRpm);
            double rpmNorm = DeterministicMath.Clamp((safeRpm - minJetRpm) / rpmSpan, 0.0, 1.0);
            powerFactor = 0.35 + 0.65 * SmoothRamp(rpmNorm, 0.05, 0.85);
        }
        else
        {
            if (safeRpm <= PistonMinContrailRpm || safePower <= PistonMinContrailPowerW)
            {
                return 0.0;
            }

            double rpmFactor = SmoothRamp(safeRpm, PistonMinContrailRpm, 1600.0);
            double powerScale = SmoothRamp(safePower, PistonMinContrailPowerW, 180_000.0);
            powerFactor = (0.45 + 0.55 * rpmFactor) * (0.50 + 0.50 * powerScale);
        }

        double humidShiftK = HumidOnsetShiftMaxK * DeterministicMath.Clamp((rh - 0.52) / 0.43, 0.0, 1.0);
        double jetShiftK = isJet ? JetOnsetBoostK : 0.0;
        double onsetK = BaseContrailOnsetTempK + humidShiftK + jetShiftK;
        double fullK = BaseContrailFullTempK + humidShiftK + jetShiftK;

        if (tempK >= onsetK)
        {
            return 0.0;
        }

        double tempFactor = SmoothRamp(onsetK - tempK, 0.0, onsetK - fullK);
        return DeterministicMath.Clamp(tempFactor * powerFactor, 0.0, 1.0);
    }

    private static double EvalEngineAt(
        EngineDefinition[] engines,
        int index,
        ReadOnlySpan<double> engineRpm,
        ReadOnlySpan<double> enginePowerWatts,
        ReadOnlySpan<bool> engineInactive,
        bool onGround,
        double tempK,
        double rh)
    {
        if (index >= engines.Length)
        {
            return 0.0;
        }

        EngineDefinition engine = engines[index];
        double rpm = index < engineRpm.Length ? engineRpm[index] : 0.0;
        double power = index < enginePowerWatts.Length ? enginePowerWatts[index] : 0.0;
        bool inactive = index < engineInactive.Length && engineInactive[index];
        return ComputeEngineContrailIntensity(
            engine.IsDirectThrust,
            engine.IdleRpm,
            engine.MaxRpm,
            rpm,
            power,
            inactive,
            onGround,
            tempK,
            rh);
    }

    private static Vec3 ComputeSingleEngineExhaustBody(
        EngineDefinition engine,
        double meanChord,
        double fuselageLength)
    {
        Vec3 pos = engine.PositionBody;
        if (DeterministicMath.Abs(pos.Y) < 0.35)
        {
            // Centreline tractor engine: place exhaust stream aft of the tailplane so it
            // clears the fuselage and cockpit in chase view.
            return new Vec3(
                -DeterministicMath.Max(4.2, fuselageLength * 0.52),
                pos.Y,
                pos.Z);
        }

        // Wing-mounted nacelle or turbojet pod: exhaust exits aft of the nacelle/nozzle.
        double aftOffset = engine.IsDirectThrust
            ? 2.40
            : DeterministicMath.Clamp(meanChord * 0.85, 2.20, 3.60);
        return new Vec3(pos.X - aftOffset, pos.Y, pos.Z);
    }

    private static double SmoothRamp(double value, double edge0, double edge1)
    {
        if (edge1 <= edge0)
        {
            return value >= edge1 ? 1.0 : 0.0;
        }

        double t = DeterministicMath.Clamp((value - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static double SanitizeClamp(double value, double min, double max) =>
        double.IsFinite(value) ? DeterministicMath.Clamp(value, min, max) : min;
}
