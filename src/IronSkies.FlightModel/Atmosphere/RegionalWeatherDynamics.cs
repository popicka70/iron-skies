using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Allocation-free instantaneous modulation computed by <see cref="RegionalWeatherDynamics"/>
/// at a geographic location and simulation time. Shared by <see cref="RegionalWeatherMap"/>
/// and <see cref="CloudFieldModel"/> so wind, clouds, precipitation, and storms evolve in lockstep.
/// </summary>
public readonly record struct DynamicsModulation(
    double CloudCoverDelta,
    double PrecipScale,
    double StormScale,
    double WindSpeedScale,
    double WindVeerDeg,
    double TempDeltaC,
    double FogBurnoffFactor,
    double VisibilityScale,
    double PressureDeltaHpa)
{
    public static readonly DynamicsModulation Identity = new(
        CloudCoverDelta: 0.0,
        PrecipScale: 1.0,
        StormScale: 1.0,
        WindSpeedScale: 1.0,
        WindVeerDeg: 0.0,
        TempDeltaC: 0.0,
        FogBurnoffFactor: 0.0,
        VisibilityScale: 1.0,
        PressureDeltaHpa: 0.0);
}

/// <summary>
/// Continuous deterministic space-time evolution parameters for a continental regional weather
/// map (spec 0117): steering-flow synoptic advection, cyclogenesis/decay intensity breathing,
/// wind veer, and diurnal solar heating / valley-fog burn-off.
/// <para>
/// When <see cref="IsActive"/> is <see langword="false"/> (all fixed presets), regional sampling
/// is completely bypassed and remains bit-identical to pre-spec behaviour. Pure <see cref="double"/>
/// and <see cref="DeterministicMath"/>; zero allocations.
/// </para>
/// </summary>
public readonly record struct RegionalWeatherDynamics(
    double DriftEastKmh,
    double DriftNorthKmh,
    double RefLatDeg,
    double StartUtcHours,
    double CyclePeriodHours,
    double CyclePhaseRad,
    double IntensityAmplitude,
    double DiurnalStrength,
    double WindVeerAmplitudeDeg)
{
    /// <summary>
    /// Smoothly bounds cumulative advection over multi-day dedicated server runs while staying
    /// within 1.8% of constant velocity over the first 4 hours of flight.
    /// </summary>
    public const double MaxDriftSpanHours = 12.0;
    public const double MaxDriftSpeedKmh = 90.0;
    public const double MinCyclePeriodHours = 2.0;
    public const double MaxCyclePeriodHours = 48.0;
    public const double MaxIntensityAmplitude = 0.55;
    public const double MaxWindVeerDeg = 35.0;

    public static readonly RegionalWeatherDynamics None = default;

    public bool IsActive =>
        DriftEastKmh != 0.0
        || DriftNorthKmh != 0.0
        || IntensityAmplitude > 0.0
        || DiurnalStrength > 0.0
        || WindVeerAmplitudeDeg > 0.0;

    public void Validate()
    {
        if (!IsActive)
        {
            return;
        }

        if (!double.IsFinite(DriftEastKmh) || DeterministicMath.Abs(DriftEastKmh) > MaxDriftSpeedKmh)
        {
            throw new ArgumentOutOfRangeException(nameof(DriftEastKmh), "Eastward synoptic drift is outside limits.");
        }

        if (!double.IsFinite(DriftNorthKmh) || DeterministicMath.Abs(DriftNorthKmh) > MaxDriftSpeedKmh)
        {
            throw new ArgumentOutOfRangeException(nameof(DriftNorthKmh), "Northward synoptic drift is outside limits.");
        }

        if (!double.IsFinite(RefLatDeg) || DeterministicMath.Abs(RefLatDeg) > 85.0)
        {
            throw new ArgumentOutOfRangeException(nameof(RefLatDeg), "Reference latitude must be in [-85, 85].");
        }

        if (!double.IsFinite(StartUtcHours) || StartUtcHours < 0.0 || StartUtcHours > 24.0)
        {
            throw new ArgumentOutOfRangeException(nameof(StartUtcHours), "Start UTC hours must be in [0, 24].");
        }

        if (!double.IsFinite(CyclePeriodHours)
            || CyclePeriodHours < MinCyclePeriodHours
            || CyclePeriodHours > MaxCyclePeriodHours)
        {
            throw new ArgumentOutOfRangeException(nameof(CyclePeriodHours), "Cycle period is outside limits.");
        }

        if (!double.IsFinite(CyclePhaseRad))
        {
            throw new ArgumentOutOfRangeException(nameof(CyclePhaseRad), "Cycle phase must be finite.");
        }

        if (!double.IsFinite(IntensityAmplitude)
            || IntensityAmplitude < 0.0
            || IntensityAmplitude > MaxIntensityAmplitude)
        {
            throw new ArgumentOutOfRangeException(nameof(IntensityAmplitude), "Intensity amplitude is outside limits.");
        }

        if (!double.IsFinite(DiurnalStrength) || DiurnalStrength < 0.0 || DiurnalStrength > 1.0)
        {
            throw new ArgumentOutOfRangeException(nameof(DiurnalStrength), "Diurnal strength must be in [0, 1].");
        }

        if (!double.IsFinite(WindVeerAmplitudeDeg)
            || WindVeerAmplitudeDeg < 0.0
            || WindVeerAmplitudeDeg > MaxWindVeerDeg)
        {
            throw new ArgumentOutOfRangeException(nameof(WindVeerAmplitudeDeg), "Wind veer amplitude is outside limits.");
        }
    }

    /// <summary>
    /// Computes the backward-advected lookup coordinates for evaluating regions and synoptic
    /// systems at <paramref name="simTimeSec"/> so weather features translate forward along
    /// (<see cref="DriftEastKmh"/>, <see cref="DriftNorthKmh"/>).
    /// </summary>
    public void AdvectLookup(
        double latDeg,
        double lonDeg,
        double simTimeSec,
        out double evalLatDeg,
        out double evalLonDeg)
    {
        if (!IsActive || simTimeSec == 0.0 || (DriftEastKmh == 0.0 && DriftNorthKmh == 0.0))
        {
            evalLatDeg = latDeg;
            evalLonDeg = lonDeg;
            return;
        }

        ComputeDriftDeltaDeg(simTimeSec, out double dLat, out double dLon);
        evalLatDeg = DeterministicMath.Clamp(latDeg - dLat, -89.5, 89.5);
        evalLonDeg = WrapLon(lonDeg - dLon);
    }

    /// <summary>
    /// Forward-advects a feature anchor (e.g. a synoptic Low/High centre or front vertex) to
    /// its map position at <paramref name="simTimeSec"/>. Exact inverse of <see cref="AdvectLookup"/>.
    /// </summary>
    public void AdvectFeature(
        double latDeg,
        double lonDeg,
        double simTimeSec,
        out double movedLatDeg,
        out double movedLonDeg)
    {
        if (!IsActive || simTimeSec == 0.0 || (DriftEastKmh == 0.0 && DriftNorthKmh == 0.0))
        {
            movedLatDeg = latDeg;
            movedLonDeg = lonDeg;
            return;
        }

        ComputeDriftDeltaDeg(simTimeSec, out double dLat, out double dLon);
        movedLatDeg = DeterministicMath.Clamp(latDeg + dLat, -89.5, 89.5);
        movedLonDeg = WrapLon(lonDeg + dLon);
    }

    /// <summary>
    /// Evaluates smooth synoptic intensity breathing and solar diurnal evolution at a place
    /// and simulation time. Returns <see cref="DynamicsModulation.Identity"/> at <c>t = 0</c>.
    /// </summary>
    public DynamicsModulation EvaluateModulation(double latDeg, double lonDeg, double simTimeSec)
    {
        if (!IsActive || simTimeSec == 0.0)
        {
            return DynamicsModulation.Identity;
        }

        double hours = simTimeSec / 3_600.0;
        double omega = DeterministicMath.TwoPi / CyclePeriodHours;

        // Spatial phase coupling gives gentle regional progression across the continent.
        double spatialShift = (lonDeg * 0.032 - latDeg * 0.024);
        double phase0 = CyclePhaseRad + spatialShift;
        double rawWave = DeterministicMath.Sin(phase0 + omega * hours) - DeterministicMath.Sin(phase0);
        double wave = 0.5 * IntensityAmplitude * rawWave; // zero at t=0, bounded in [-IntensityAmplitude, +IntensityAmplitude]

        // Local solar heating curve peaking around 15:00 local solar time.
        double localHour0 = StartUtcHours + lonDeg / 15.0;
        double localHourT = localHour0 + hours;
        double sun0 = DeterministicMath.Sin((localHour0 - 9.0) * DeterministicMath.Pi / 12.0);
        double sunT = DeterministicMath.Sin((localHourT - 9.0) * DeterministicMath.Pi / 12.0);
        double diurnalDelta = (sunT - sun0) * DiurnalStrength; // zero at t=0
        double positiveHeating = DeterministicMath.Max(0.0, diurnalDelta);

        double tempDeltaC = DeterministicMath.Clamp(diurnalDelta * 2.4 - wave * 2.2, -5.0, 5.0);
        double fogBurnoff = DeterministicMath.Clamp(positiveHeating * 0.55, 0.0, 0.78);
        double cloudDelta = DeterministicMath.Clamp(wave * 0.55 + positiveHeating * 0.12, -0.35, 0.35);
        double precipScale = DeterministicMath.Clamp(1.0 + wave * 1.10 + positiveHeating * 0.18, 0.45, 1.55);
        double stormScale = DeterministicMath.Clamp(1.0 + wave * 1.25 + positiveHeating * 0.40, 0.40, 1.65);
        double windSpeedScale = DeterministicMath.Clamp(1.0 + wave * 0.55, 0.75, 1.30);

        double veerPhase0 = CyclePhaseRad * 0.7 + spatialShift * 0.5;
        double windVeerDeg = WindVeerAmplitudeDeg * 0.5
            * (DeterministicMath.Sin(veerPhase0 + omega * 0.85 * hours) - DeterministicMath.Sin(veerPhase0));
        double visScale = DeterministicMath.Clamp(1.0 - wave * 0.60, 0.65, 1.45);
        double pressureDeltaHpa = DeterministicMath.Clamp(-wave * 9.5, -7.0, 7.0);

        return new DynamicsModulation(
            CloudCoverDelta: cloudDelta,
            PrecipScale: precipScale,
            StormScale: stormScale,
            WindSpeedScale: windSpeedScale,
            WindVeerDeg: windVeerDeg,
            TempDeltaC: tempDeltaC,
            FogBurnoffFactor: fogBurnoff,
            VisibilityScale: visScale,
            PressureDeltaHpa: pressureDeltaHpa);
    }

    /// <summary>
    /// Modulates one cloud deck's coverage consistently in both <see cref="RegionalWeatherMap"/>
    /// and <see cref="CloudFieldModel"/>: shallow fog/stratus thins under morning solar heating,
    /// while higher decks thicken/break gently with synoptic breathing.
    /// </summary>
    public static double ApplyCloudCoverage(double coverage, double baseMslM, in DynamicsModulation mod)
    {
        if (coverage <= 0.005)
        {
            return coverage;
        }

        double result = coverage;
        if (baseMslM < CloudTypeClassifier.FogBaseMaxM && mod.FogBurnoffFactor > 0.0)
        {
            result *= 1.0 - mod.FogBurnoffFactor;
        }

        // Smooth edge taper keeps clear skies clear and overcast layers continuous.
        double edgeWeight = DeterministicMath.Clamp(result * (1.0 - result) * 4.0 + 0.25, 0.25, 1.0);
        result = DeterministicMath.Clamp(result + mod.CloudCoverDelta * edgeWeight, 0.0, 1.0);
        return result > 0.005 ? result : 0.0;
    }

    /// <summary>Scales and veers a horizontal ENU wind vector cleanly without allocation.</summary>
    public static void ApplyWind(
        double windEast,
        double windNorth,
        in DynamicsModulation mod,
        double maxWindMs,
        out double outEast,
        out double outNorth)
    {
        double angleRad = mod.WindVeerDeg * DeterministicMath.DegToRad;
        double cosA = DeterministicMath.Cos(angleRad);
        double sinA = DeterministicMath.Sin(angleRad);
        // Positive veer rotates clockwise (north -> east).
        double e = (windEast * cosA + windNorth * sinA) * mod.WindSpeedScale;
        double n = (-windEast * sinA + windNorth * cosA) * mod.WindSpeedScale;
        double speedSq = e * e + n * n;
        if (speedSq > maxWindMs * maxWindMs)
        {
            double s = maxWindMs / DeterministicMath.Sqrt(speedSq);
            e *= s;
            n *= s;
        }

        outEast = e;
        outNorth = n;
    }

    private void ComputeDriftDeltaDeg(double simTimeSec, out double dLat, out double dLon)
    {
        double hours = simTimeSec / 3_600.0;
        double effHours = MaxDriftSpanHours * DeterministicMath.Sin(hours / MaxDriftSpanHours);
        dLat = DriftNorthKmh * effHours / SynopticFieldModel.KmPerDegreeLat;
        double cosRef = DeterministicMath.Max(0.25, DeterministicMath.Cos(RefLatDeg * DeterministicMath.DegToRad));
        dLon = DriftEastKmh * effHours / (SynopticFieldModel.KmPerDegreeLat * cosRef);
    }

    private static double WrapLon(double lonDeg)
    {
        double wrapped = (lonDeg + 180.0) % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        return wrapped - 180.0;
    }
}
