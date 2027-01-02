using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Synoptic pressure center polarity (Northern Hemisphere cyclonic/anticyclonic).</summary>
public enum SynopticSystemKind
{
    Low = 0,
    High = 1,
}

/// <summary>Synoptic surface front classification matching WMO chart conventions.</summary>
public enum SynopticFrontKind
{
    Cold = 0,
    Warm = 1,
    Occluded = 2,
}

/// <summary>
/// Immutable specification of one rotating synoptic cyclone (<see cref="SynopticSystemKind.Low"/>)
/// or anticyclone (<see cref="SynopticSystemKind.High"/>) deterministically derived from a
/// continental preset's <see cref="WeatherRegion"/> cells. Pure <see cref="double"/> precision.
/// </summary>
public readonly record struct SynopticSystem(
    SynopticSystemKind Kind,
    double CenterLatDeg,
    double CenterLonDeg,
    double CentralPressureHpa,
    double CoreRadiusKm,
    double OuterRadiusKm,
    double MaxTangentialWindMs,
    double SpiralTightness,
    double ColdFrontHeadingDeg,
    double WarmFrontHeadingDeg,
    double OccludedSpanRad,
    double CloudIntensity,
    double PrecipIntensity,
    double ThunderstormActivity,
    double PhaseRad);

/// <summary>
/// Allocation-free synoptic pressure, rotating Rankine-Ekman wind, spiral comma-cloud,
/// frontal precipitation, and dry-slot sample evaluated at one geodetic position and time.
/// </summary>
public readonly record struct SynopticFieldSample(
    double PressureHpa,
    double VortexWeight,
    double VortexWindEastMs,
    double VortexWindNorthMs,
    double CommaCloudAdd,
    double DrySlotSuppress,
    double HighCloudAdd,
    double PrecipBandAdd,
    double StormBoost);

/// <summary>
/// Deterministic, engine-free, allocation-free extratropical cyclone and anticyclone model.
/// Bakes well-separated rotating <c>L</c>/<c>H</c> systems from <see cref="WeatherRegion"/>
/// collections so multiplayer peers remain bit-identical with zero <c>NetProtocol</c> changes.
/// </summary>
public static class SynopticFieldModel
{
    public const int MinRegionsForSynopticBake = 5;
    public const int MaxLows = 2;
    public const int MaxHighs = 2;
    public const double MinSystemSeparationKm = 780.0;
    public const double KmPerDegreeLat = 111.19492664455873;
    public const double StandardPressureHpa = 1013.5;
    public const double MinPressureHpa = 970.0;
    public const double MaxPressureHpa = 1038.0;
    public const double AngularDriftRadPerSec = 1.5e-5;

    // cos/sin of inflow (18 deg) for NH Low and outflow (14 deg) for NH High.
    private const double LowInflowCos = 0.9510565162951535;
    private const double LowInflowSin = 0.3090169943749474;
    private const double HighOutflowCos = 0.9702957262759965;
    private const double HighOutflowSin = 0.24192189559966773;

    private const double SpiralRefRadiusRatioMin = 0.14;

    /// <summary>
    /// Deterministically derives up to 2 rotating Lows and 2 Highs from <paramref name="regions"/>.
    /// Returns an empty array for small uniform/unit-test presets (&lt; 5 regions).
    /// </summary>
    public static SynopticSystem[] BakeFromRegions(WeatherRegion[]? regions)
    {
        if (regions is null || regions.Length < MinRegionsForSynopticBake)
        {
            return Array.Empty<SynopticSystem>();
        }

        int n = regions.Length;
        double[] lowScores = new double[n];
        double[] highScores = new double[n];
        bool[] used = new bool[n];

        for (int i = 0; i < n; i++)
        {
            WeatherRegion r = regions[i];
            double lowCov = r.LowCloud.Coverage;
            double midCov = r.MidCloud.Coverage;
            double highCov = r.HighCloud.Coverage;
            double totalCov = 1.0 - (1.0 - lowCov) * (1.0 - midCov) * (1.0 - highCov);
            double windNorm = DeterministicMath.Clamp(r.SurfaceWindSpeedMs / 20.0, 0.0, 1.0);
            double highWindInv = 1.0 - DeterministicMath.Clamp(r.SurfaceWindSpeedMs / 14.0, 0.0, 1.0);

            lowScores[i] = r.PrecipitationIntensity * 0.45
                + windNorm * 0.28
                + lowCov * 0.17
                + r.ThunderstormActivity * 0.10;

            highScores[i] = (r.PrecipitationIntensity <= 0.10 && lowCov <= 0.45)
                ? (1.0 - totalCov) * 0.50 + highWindInv * 0.30 + (1.0 - r.PrecipitationIntensity) * 0.20
                : 0.0;
        }

        var picked = new List<SynopticSystem>(MaxLows + MaxHighs);

        // Select up to MaxLows strongest separated cyclonic centers.
        for (int slot = 0; slot < MaxLows; slot++)
        {
            int bestIdx = -1;
            double bestScore = 0.48;
            for (int i = 0; i < n; i++)
            {
                if (used[i] || lowScores[i] < bestScore)
                {
                    continue;
                }

                if (IsTooClose(regions[i].LatDeg, regions[i].LonDeg, picked))
                {
                    continue;
                }

                bestScore = lowScores[i];
                bestIdx = i;
            }

            if (bestIdx < 0)
            {
                break;
            }

            used[bestIdx] = true;
            WeatherRegion seed = regions[bestIdx];

            // Refine vortex eye slightly toward storm-weighted centroid of nearby trough neighbors.
            double wSum = bestScore * seed.Weight;
            double latSum = seed.LatDeg * wSum;
            double lonRef = seed.LonDeg;
            double dLonSum = 0.0;
            double maxWind = seed.SurfaceWindSpeedMs;
            double maxPrecip = seed.PrecipitationIntensity;
            double maxThunder = seed.ThunderstormActivity;

            for (int j = 0; j < n; j++)
            {
                if (j == bestIdx || lowScores[j] < 0.36)
                {
                    continue;
                }

                double distKm = RegionalWeatherMap.GreatCircleDistanceKm(
                    seed.LatDeg, seed.LonDeg, regions[j].LatDeg, regions[j].LonDeg);
                if (distKm > 360.0)
                {
                    continue;
                }

                double w = lowScores[j] * regions[j].Weight * (1.0 - distKm / 420.0);
                if (w <= 0.0)
                {
                    continue;
                }

                wSum += w;
                latSum += regions[j].LatDeg * w;
                dLonSum += WrapLonDelta(regions[j].LonDeg - lonRef) * w;
                maxWind = DeterministicMath.Max(maxWind, regions[j].SurfaceWindSpeedMs);
                maxPrecip = DeterministicMath.Max(maxPrecip, regions[j].PrecipitationIntensity);
                maxThunder = DeterministicMath.Max(maxThunder, regions[j].ThunderstormActivity);
            }

            double centerLat = DeterministicMath.Clamp(latSum / wSum, -75.0, 75.0);
            double centerLon = WrapLon(lonRef + dLonSum / wSum);

            if (IsTooClose(centerLat, centerLon, picked))
            {
                centerLat = seed.LatDeg;
                centerLon = seed.LonDeg;
            }

            double centralP = DeterministicMath.Clamp(1008.0 - bestScore * 30.0 - maxWind * 0.45, 972.0, 1004.0);
            double coreR = DeterministicMath.Clamp(220.0 + (1.0 - bestScore) * 90.0, 190.0, 320.0);
            double outerR = DeterministicMath.Clamp(860.0 + bestScore * 420.0, 820.0, 1280.0);
            double maxTanWind = DeterministicMath.Clamp(
                DeterministicMath.Max(maxWind * 0.95, 8.0 + (1012.0 - centralP) * 0.42),
                7.0,
                26.0);
            double spiralTight = 1.05 + 0.35 * bestScore;
            double coldHeading = 212.0 + 18.0 * DeterministicMath.Sin(centerLat * 0.31 + centerLon * 0.19);
            double warmHeading = 108.0 + 16.0 * DeterministicMath.Cos(centerLat * 0.27 - centerLon * 0.23);
            double occSpan = 1.35 + 0.95 * bestScore;
            double phase = (centerLat * 0.47 + centerLon * 0.71) * 0.5;

            picked.Add(new SynopticSystem(
                Kind: SynopticSystemKind.Low,
                CenterLatDeg: centerLat,
                CenterLonDeg: centerLon,
                CentralPressureHpa: centralP,
                CoreRadiusKm: coreR,
                OuterRadiusKm: outerR,
                MaxTangentialWindMs: maxTanWind,
                SpiralTightness: spiralTight,
                ColdFrontHeadingDeg: coldHeading,
                WarmFrontHeadingDeg: warmHeading,
                OccludedSpanRad: occSpan,
                CloudIntensity: DeterministicMath.Clamp(0.68 + bestScore * 0.32, 0.0, 1.0),
                PrecipIntensity: DeterministicMath.Clamp(maxPrecip, 0.25, 1.0),
                ThunderstormActivity: DeterministicMath.Clamp(maxThunder, 0.0, 1.0),
                PhaseRad: phase));
        }

        // Select up to MaxHighs strongest separated anticyclonic domes.
        for (int slot = 0; slot < MaxHighs; slot++)
        {
            int bestIdx = -1;
            double bestScore = 0.52;
            for (int i = 0; i < n; i++)
            {
                if (used[i] || highScores[i] < bestScore)
                {
                    continue;
                }

                if (IsTooClose(regions[i].LatDeg, regions[i].LonDeg, picked))
                {
                    continue;
                }

                bestScore = highScores[i];
                bestIdx = i;
            }

            if (bestIdx < 0)
            {
                break;
            }

            used[bestIdx] = true;
            WeatherRegion seed = regions[bestIdx];
            double centralP = DeterministicMath.Clamp(1019.0 + bestScore * 14.0, 1020.0, 1035.0);
            double maxTanWind = DeterministicMath.Clamp(4.0 + bestScore * 4.5, 3.5, 9.0);

            picked.Add(new SynopticSystem(
                Kind: SynopticSystemKind.High,
                CenterLatDeg: seed.LatDeg,
                CenterLonDeg: seed.LonDeg,
                CentralPressureHpa: centralP,
                CoreRadiusKm: 320.0,
                OuterRadiusKm: 1350.0,
                MaxTangentialWindMs: maxTanWind,
                SpiralTightness: 0.0,
                ColdFrontHeadingDeg: 0.0,
                WarmFrontHeadingDeg: 0.0,
                OccludedSpanRad: 0.0,
                CloudIntensity: 0.0,
                PrecipIntensity: 0.0,
                ThunderstormActivity: 0.0,
                PhaseRad: 0.0));
        }

        return picked.Count == 0 ? Array.Empty<SynopticSystem>() : picked.ToArray();
    }

    /// <summary>
    /// Evaluates continuous synoptic MSLP, rotating Rankine-Ekman wind, logarithmic comma-cloud
    /// spiral arms, frontal precipitation bands, and dry-slot / anticyclone clearing at a point.
    /// Zero allocations; pure <see cref="double"/> + <see cref="DeterministicMath"/>.
    /// </summary>
    public static SynopticFieldSample EvaluateAt(
        SynopticSystem[] systems,
        double latDeg,
        double lonDeg,
        double simTimeSec = 0.0)
    {
        double wrappedLonDeg = WrapLon(lonDeg);
        double pressure = StandardPressureHpa
            + 2.2 * DeterministicMath.Sin((48.0 - latDeg) * 0.065)
            + 1.2 * DeterministicMath.Sin(wrappedLonDeg * (5.0 * DeterministicMath.DegToRad) + latDeg * 0.05);

        if (systems.Length == 0)
        {
            return new SynopticFieldSample(
                DeterministicMath.Clamp(pressure, MinPressureHpa, MaxPressureHpa),
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0);
        }

        double rotOffset = simTimeSec * AngularDriftRadPerSec;
        double windEastSum = 0.0;
        double windNorthSum = 0.0;
        double windWeightSum = 0.0;
        double maxVortexWeight = 0.0;

        double commaCloud = 0.0;
        double drySlot = 0.0;
        double highCloud = 0.0;
        double precipBand = 0.0;
        double stormBoost = 0.0;

        for (int i = 0; i < systems.Length; i++)
        {
            SynopticSystem sys = systems[i];
            double midLat = 0.5 * (latDeg + sys.CenterLatDeg);
            double cosLat = DeterministicMath.Max(0.15, DeterministicMath.Cos(midLat * DeterministicMath.DegToRad));
            double dxKm = WrapLonDelta(lonDeg - sys.CenterLonDeg) * KmPerDegreeLat * cosLat;
            double dyKm = (latDeg - sys.CenterLatDeg) * KmPerDegreeLat;
            double rKm = DeterministicMath.Sqrt(dxKm * dxKm + dyKm * dyKm);

            // Smooth Gaussian-Lorentzian MSLP anomaly (extends slightly beyond OuterRadiusKm).
            double rP = sys.OuterRadiusKm * 0.52;
            double pRatio = rKm / rP;
            pressure += (sys.CentralPressureHpa - StandardPressureHpa) * DeterministicMath.Exp(-pRatio * pRatio);

            if (rKm >= sys.OuterRadiusKm * 1.15)
            {
                continue;
            }

            double outerFade = 1.0 - SmoothStep(sys.OuterRadiusKm * 0.62, sys.OuterRadiusKm * 1.12, rKm);
            double u = rKm / sys.CoreRadiusKm;
            double rankine = (2.0 * u / (1.0 + u * u)) * outerFade;

            double invR = rKm > 1e-6 ? 1.0 / rKm : 0.0;
            double rx = dxKm * invR;
            double ry = dyKm * invR;

            double hemi = sys.CenterLatDeg < 0.0 ? -1.0 : 1.0;

            if (sys.Kind == SynopticSystemKind.Low)
            {
                // Cyclonic tangent (NH CCW (-ry, +rx), SH CW (+ry, -rx)) rotated 18 deg inward toward (-rx, -ry).
                double dirE = (-ry * hemi) * LowInflowCos - rx * LowInflowSin;
                double dirN = (rx * hemi) * LowInflowCos - ry * LowInflowSin;
                double speed = sys.MaxTangentialWindMs * rankine;
                double w = SmoothStep(0.0, 0.14, outerFade) * SmoothStep(0.18, 0.75, u) * outerFade * 0.76;

                windEastSum += dirE * speed * w;
                windNorthSum += dirN * speed * w;
                windWeightSum += w;
                maxVortexWeight = DeterministicMath.Max(maxVortexWeight, w);

                // Logarithmic spiral coordinate: trails cyclonic spin in each hemisphere.
                double theta = DeterministicMath.Atan2(dyKm, dxKm);
                double rRatio = DeterministicMath.Max(u, SpiralRefRadiusRatioMin);
                double phi = WrapPi(theta + hemi * (rotOffset + sys.SpiralTightness * DeterministicMath.Log(rRatio)));

                double phiCold = WrapPi((90.0 - sys.ColdFrontHeadingDeg) * DeterministicMath.DegToRad);
                double phiWarm = WrapPi((90.0 - sys.WarmFrontHeadingDeg) * DeterministicMath.DegToRad);

                // Subtle deterministic fibrous filament modulation (2 rotated trig octaves, zero alloc).
                double filA = DeterministicMath.Sin(rKm * 0.017 + phi * 3.0 + sys.PhaseRad);
                double filB = DeterministicMath.Cos(rKm * 0.031 - phi * 5.0 + sys.PhaseRad * 1.7);
                double filament = DeterministicMath.Clamp(0.84 + 0.12 * filA + 0.08 * filB, 0.62, 1.08);

                // 1. Trailing cold-front spiral arm (dense narrow ribbon curling from triple point outward).
                double dCold = WrapPi(phi - phiCold);
                double coldWidth = 0.36 + 0.10 * SmoothStep(1.2, 4.5, u);
                double coldRadial = SmoothStep(0.22, 0.72, u) * (1.0 - SmoothStep(sys.OuterRadiusKm * 0.68, sys.OuterRadiusKm * 1.05, rKm));
                double coldGaussian = DeterministicMath.Exp(-(dCold * dCold) / (2.0 * coldWidth * coldWidth));
                double coldBand = coldGaussian * coldRadial * filament;

                // 2. Occluded comma head wrapping CCW around the N/W side of the core.
                double dOccCenter = WrapPi(phi - (phiCold + sys.OccludedSpanRad * 0.58));
                double occHalf = sys.OccludedSpanRad * 0.52;
                double occAng = DeterministicMath.Exp(-(dOccCenter * dOccCenter) / (2.0 * occHalf * occHalf));
                double occRadial = SmoothStep(0.14, 0.45, u) * (1.0 - SmoothStep(1.35, 2.35, u));
                double occBand = occAng * occRadial * DeterministicMath.Clamp(0.88 + 0.14 * filA, 0.70, 1.08);

                // 3. Broad warm-front stratiform shield extending ESE/E ahead of the center.
                double dWarm = WrapPi(phi - phiWarm);
                double warmWidth = 0.58;
                double warmRadial = SmoothStep(0.35, 0.90, u) * (1.0 - SmoothStep(sys.OuterRadiusKm * 0.50, sys.OuterRadiusKm * 0.92, rKm));
                double warmBand = DeterministicMath.Exp(-(dWarm * dWarm) / (2.0 * warmWidth * warmWidth)) * warmRadial * filament;

                // 4. Mid-level cirrus/cirrostratus outflow plume sweeping downwind ahead of fronts.
                double dCirrus = WrapPi(phi - (phiWarm - 0.18));
                double cirrusBand = DeterministicMath.Exp(-(dCirrus * dCirrus) / (2.0 * 0.92 * 0.92))
                    * SmoothStep(0.25, 1.1, u) * outerFade * 0.62;

                // 5. Crisp dry slot immediately behind (CW of) the cold front carving the comma eye.
                double dSlot = WrapPi(phi - (phiCold - 0.80));
                double slotAng = DeterministicMath.Exp(-(dSlot * dSlot) / (2.0 * 0.42 * 0.42));
                double slotRadial = SmoothStep(0.24, 0.75, u) * (1.0 - SmoothStep(sys.OuterRadiusKm * 0.56, sys.OuterRadiusKm * 0.92, rKm));
                double localDrySlot = slotAng * slotRadial * (1.0 - coldBand * 0.85) * (1.0 - occBand * 0.65) * 0.82;

                // 6. Post-frontal cold-sector cellular cumulus field (W/NW behind the dry slot).
                double dColdSec = WrapPi(phi - (phiCold - 1.75));
                double cellWave = 0.5 + 0.5 * DeterministicMath.Sin(rKm * 0.045 + theta * 9.0 + sys.PhaseRad);
                double cellCluster = DeterministicMath.Exp(-(dColdSec * dColdSec) / (2.0 * 0.65 * 0.65))
                    * SmoothStep(0.85, 1.75, u) * (1.0 - SmoothStep(sys.OuterRadiusKm * 0.62, sys.OuterRadiusKm * 0.98, rKm))
                    * (0.14 + 0.24 * cellWave) * (1.0 - localDrySlot);

                double localCloud = DeterministicMath.Clamp(
                    DeterministicMath.Max(coldBand, DeterministicMath.Max(occBand, warmBand * 0.88)) + cellCluster,
                    0.0,
                    1.0) * sys.CloudIntensity;

                double precipRadial = 1.0 - SmoothStep(sys.OuterRadiusKm * 0.38, sys.OuterRadiusKm * 0.68, rKm);
                double localPrecip = DeterministicMath.Clamp(
                    (coldBand * 0.95 + occBand * 0.88 + warmBand * 0.58) * precipRadial,
                    0.0,
                    1.0) * sys.PrecipIntensity;

                double localStorm = DeterministicMath.Clamp(
                    (coldBand * 0.90 + occBand * 0.65) * precipRadial,
                    0.0,
                    1.0) * sys.ThunderstormActivity;

                commaCloud = DeterministicMath.Max(commaCloud, localCloud);
                highCloud = DeterministicMath.Max(highCloud, DeterministicMath.Max(cirrusBand, DeterministicMath.Max(coldBand * 0.85, warmBand * 0.72)) * sys.CloudIntensity);
                precipBand = DeterministicMath.Max(precipBand, localPrecip);
                stormBoost = DeterministicMath.Max(stormBoost, localStorm);
                drySlot = DeterministicMath.Max(drySlot, localDrySlot);
            }
            else
            {
                // Anticyclonic tangent (NH CW (+ry, -rx), SH CCW (-ry, +rx)) rotated 14 deg outward toward (+rx, +ry).
                double dirE = (ry * hemi) * HighOutflowCos + rx * HighOutflowSin;
                double dirN = (-rx * hemi) * HighOutflowCos + ry * HighOutflowSin;
                double speed = sys.MaxTangentialWindMs * rankine;
                double w = (0.38 + 0.24 * SmoothStep(0.10, 0.75, u)) * outerFade;

                windEastSum += dirE * speed * w;
                windNorthSum += dirN * speed * w;
                windWeightSum += w;
                maxVortexWeight = DeterministicMath.Max(maxVortexWeight, w * 0.82);

                // Anticyclonic subsidence dome suppresses low/mid cloud & precipitation cleanly.
                double clearDome = (1.0 - SmoothStep(sys.OuterRadiusKm * 0.28, sys.OuterRadiusKm * 0.78, rKm));
                drySlot = DeterministicMath.Max(drySlot, clearDome * 0.85);
            }
        }

        double vortexWeight = DeterministicMath.Clamp(maxVortexWeight, 0.0, 0.78);
        double vx = windWeightSum > 1e-9 ? windEastSum / windWeightSum : 0.0;
        double vy = windWeightSum > 1e-9 ? windNorthSum / windWeightSum : 0.0;

        // Strong active frontal comma bands override gentle outer subsidence edges.
        double netDrySlot = DeterministicMath.Clamp(drySlot * (1.0 - commaCloud * 0.75), 0.0, 0.88);
        double netPrecip = DeterministicMath.Clamp(precipBand * (1.0 - netDrySlot * 0.90), 0.0, 1.0);

        return new SynopticFieldSample(
            PressureHpa: DeterministicMath.Clamp(pressure, MinPressureHpa, MaxPressureHpa),
            VortexWeight: vortexWeight,
            VortexWindEastMs: vx,
            VortexWindNorthMs: vy,
            CommaCloudAdd: DeterministicMath.Clamp(commaCloud, 0.0, 1.0),
            DrySlotSuppress: netDrySlot,
            HighCloudAdd: DeterministicMath.Clamp(highCloud, 0.0, 1.0),
            PrecipBandAdd: netPrecip,
            StormBoost: DeterministicMath.Clamp(stormBoost, 0.0, 1.0));
    }

    /// <summary>
    /// Computes deterministic synoptic MSLP (hPa) at (<paramref name="latDeg"/>, <paramref name="lonDeg"/>),
    /// using baked <see cref="SynopticSystem"/> pressure centers when present or falling back smoothly
    /// to a local atmospheric heuristic otherwise.
    /// </summary>
    public static double ComputePressureHpa(
        RegionalWeatherMap map,
        double latDeg,
        double lonDeg,
        double simTimeSec = 0.0)
    {
        if (map.SynopticSystems.Count > 0)
        {
            return map.SamplePressureHpa(latDeg, lonDeg, simTimeSec);
        }

        WeatherSample sample = map.SampleAt(latDeg, lonDeg, WeatherMapPreviewModel.PreviewSampleAltM, simTimeSec, 0.0);
        return EstimateLegacyPressureHpa(in sample);
    }

    internal static double EstimateLegacyPressureHpa(in WeatherSample sample)
    {
        double pressure = 1015.0;
        pressure -= sample.PrecipitationIntensity * 16.0;
        pressure -= sample.ThunderstormActivity * 8.0;
        pressure -= DeterministicMath.Max(0.0, sample.WindSpeedMs - 6.0) * 1.15;
        pressure -= (sample.TotalCloudCoverage - 0.35) * 9.0;
        if (sample.PrecipitationIntensity <= 0.02 && sample.TotalCloudCoverage < 0.25 && sample.WindSpeedMs < 7.0)
        {
            pressure += 10.5;
        }

        return DeterministicMath.Clamp(pressure, 972.0, 1036.0);
    }

    internal static double WrapPi(double rad)
    {
        double twoPi = 2.0 * DeterministicMath.Pi;
        double w = (rad + DeterministicMath.Pi) % twoPi;
        if (w < 0.0)
        {
            w += twoPi;
        }

        return w - DeterministicMath.Pi;
    }

    private static bool IsTooClose(double latDeg, double lonDeg, List<SynopticSystem> existing)
    {
        for (int i = 0; i < existing.Count; i++)
        {
            double distKm = RegionalWeatherMap.GreatCircleDistanceKm(
                latDeg, lonDeg, existing[i].CenterLatDeg, existing[i].CenterLonDeg);
            if (distKm < MinSystemSeparationKm)
            {
                return true;
            }
        }

        return false;
    }

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        double denom = edge1 - edge0;
        if (denom <= 1e-12)
        {
            return x >= edge1 ? 1.0 : 0.0;
        }

        double t = DeterministicMath.Clamp((x - edge0) / denom, 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    /// <summary>Wraps a longitude delta (degrees) across the <c>±180°</c> Antimeridian into <c>[-180, 180]</c>.</summary>
    public static double WrapDeltaLonDeg(double dLonDeg) =>
        World.GlobalBiomeModel.WrapDeltaLonDeg(dLonDeg);

    private static double WrapLon(double lonDeg) =>
        World.GlobalBiomeModel.WrapLonDeg(lonDeg);

    private static double WrapLonDelta(double dLonDeg) =>
        World.GlobalBiomeModel.WrapDeltaLonDeg(dLonDeg);
}
