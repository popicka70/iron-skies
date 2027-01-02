using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Deterministic, allocation-free continental weather field over WGS84 coordinates.
/// Blends regional cells (<see cref="WeatherRegion"/>) with smooth cosine falloff and
/// falls back continuously to the preset's global baseline outside cell radii.
/// </summary>
public sealed class RegionalWeatherMap
{
    public const int MaxRegions = 64;
    public const double EarthRadiusKm = 6_371.0;
    public const double DefaultClearVisibilityKm = 80.0;

    private readonly double _baseWindSpeedMs;
    private readonly double _baseWindDirectionDeg;
    private readonly double _baseShearExponent;
    private readonly double _baseGradientHeightM;
    private readonly double _baseSurfaceTurbulence;
    private readonly double _baseTurbulenceScaleHeightM;
    private readonly double _baseTurbulenceFloor;
    private readonly double? _baseVisibilityKm;
    private readonly double? _baseHazeTopAglM;
    private readonly double _baseTempOffsetC;
    private readonly double? _baseFreezingLevelMslM;
    private readonly WeatherProfile? _baseProfile;
    private readonly CloudLayerSpec[] _baseCloudLayers;
    private readonly CloudLayerSpec _baseLowCloud;
    private readonly CloudLayerSpec _baseMidCloud;
    private readonly CloudLayerSpec _baseHighCloud;
    private readonly PrecipitationKind? _baseExplicitPrecipKind;
    private readonly double _basePrecipIntensity;
    private readonly double _baseThunderstormActivity;
    private readonly WeatherRegion[] _regions;
    private readonly SynopticSystem[] _synopticSystems;
    private readonly RegionalWeatherDynamics _dynamics;

    public RegionalWeatherMap(
        double surfaceWindSpeedMs,
        double surfaceWindDirectionDeg,
        double shearExponent,
        double gradientHeightM,
        double surfaceTurbulence,
        double turbulenceScaleHeightM,
        double turbulenceFloor,
        double? visibilityKm = null,
        double? hazeTopM = null,
        double surfaceTemperatureOffsetC = 0.0,
        double? freezingLevelMslM = null,
        CloudLayerSpec[]? cloudLayers = null,
        PrecipitationKind? precipitationKind = null,
        double precipitationIntensity = 0.0,
        double thunderstormActivity = 0.0,
        WeatherRegion[]? regions = null,
        SynopticSystem[]? synopticSystems = null,
        WeatherProfile? profile = null,
        RegionalWeatherDynamics dynamics = default)
    {
        WeatherRegion.ValidateAtmosphericParameters(
            surfaceWindSpeedMs,
            surfaceWindDirectionDeg,
            shearExponent,
            gradientHeightM,
            surfaceTurbulence,
            turbulenceScaleHeightM,
            turbulenceFloor,
            visibilityKm,
            hazeTopM,
            surfaceTemperatureOffsetC,
            freezingLevelMslM,
            precipitationKind,
            precipitationIntensity,
            thunderstormActivity);

        if (regions is not null && regions.Length > MaxRegions)
        {
            throw new ArgumentOutOfRangeException(
                nameof(regions),
                $"A weather preset may define at most {MaxRegions} regions (got {regions.Length}).");
        }

        _baseWindSpeedMs = surfaceWindSpeedMs;
        _baseWindDirectionDeg = WeatherRegion.NormalizeDirection(surfaceWindDirectionDeg);
        _baseShearExponent = shearExponent;
        _baseGradientHeightM = gradientHeightM;
        _baseSurfaceTurbulence = surfaceTurbulence;
        _baseTurbulenceScaleHeightM = turbulenceScaleHeightM;
        _baseTurbulenceFloor = turbulenceFloor;
        _baseVisibilityKm = visibilityKm;
        _baseHazeTopAglM = hazeTopM;
        _baseTempOffsetC = surfaceTemperatureOffsetC;
        _baseFreezingLevelMslM = freezingLevelMslM ?? profile?.FreezingLevelMslM;
        _baseProfile = profile;
        _baseCloudLayers = WeatherRegion.CopyAndValidateCloudLayers(cloudLayers);
        CloudLayerSpec.BakeCanonicalBands(
            _baseCloudLayers,
            out _baseLowCloud,
            out _baseMidCloud,
            out _baseHighCloud);
        _baseExplicitPrecipKind = precipitationKind;
        _basePrecipIntensity = precipitationIntensity;
        _baseThunderstormActivity = thunderstormActivity;

        if (regions is null || regions.Length == 0)
        {
            _regions = Array.Empty<WeatherRegion>();
        }
        else
        {
            _regions = new WeatherRegion[regions.Length];
            for (int i = 0; i < regions.Length; i++)
            {
                _regions[i] = regions[i]
                    ?? throw new ArgumentNullException(nameof(regions), $"Region #{i} is null.");
            }
        }

        _synopticSystems = synopticSystems ?? SynopticFieldModel.BakeFromRegions(_regions);
        dynamics.Validate();
        _dynamics = dynamics;
    }

    public IReadOnlyList<WeatherRegion> Regions => _regions;
    public IReadOnlyList<SynopticSystem> SynopticSystems => _synopticSystems;
    public IReadOnlyList<CloudLayerSpec> BaselineCloudLayers => _baseCloudLayers;
    public RegionalWeatherDynamics Dynamics => _dynamics;

    /// <summary>
    /// Samples the continuous synoptic mean sea-level pressure (hPa) at a WGS84 point.
    /// Zero allocations; deterministic.
    /// </summary>
    public double SamplePressureHpa(double latDeg, double lonDeg, double simTimeSec = 0.0)
    {
        if (_synopticSystems.Length > 0)
        {
            double evalLat = latDeg;
            double evalLon = lonDeg;
            double deltaHpa = 0.0;
            if (_dynamics.IsActive && simTimeSec != 0.0)
            {
                _dynamics.AdvectLookup(latDeg, lonDeg, simTimeSec, out evalLat, out evalLon);
                deltaHpa = _dynamics.EvaluateModulation(latDeg, lonDeg, simTimeSec).PressureDeltaHpa;
            }

            double pressure = SynopticFieldModel.EvaluateAt(_synopticSystems, evalLat, evalLon, simTimeSec).PressureHpa
                + deltaHpa;
            return DeterministicMath.Clamp(
                pressure,
                SynopticFieldModel.MinPressureHpa,
                SynopticFieldModel.MaxPressureHpa);
        }

        WeatherSample sample = SampleAt(latDeg, lonDeg, WeatherMapPreviewModel.PreviewSampleAltM, simTimeSec, 0.0);
        return SynopticFieldModel.EstimateLegacyPressureHpa(in sample);
    }

    /// <summary>
    /// Haversine great-circle distance (km) on a spherical Earth of radius
    /// <see cref="EarthRadiusKm"/>, evaluated solely with <see cref="DeterministicMath"/>.
    /// </summary>
    public static double GreatCircleDistanceKm(
        double lat1Deg,
        double lon1Deg,
        double lat2Deg,
        double lon2Deg)
    {
        double lat1 = lat1Deg * DeterministicMath.DegToRad;
        double lat2 = lat2Deg * DeterministicMath.DegToRad;
        double dLat = (lat2Deg - lat1Deg) * DeterministicMath.DegToRad;
        double dLon = WrapLongitudeDeltaDeg(lon2Deg - lon1Deg) * DeterministicMath.DegToRad;

        double sinHalfLat = DeterministicMath.Sin(dLat * 0.5);
        double sinHalfLon = DeterministicMath.Sin(dLon * 0.5);
        double a = sinHalfLat * sinHalfLat
            + DeterministicMath.Cos(lat1) * DeterministicMath.Cos(lat2) * sinHalfLon * sinHalfLon;
        a = DeterministicMath.Clamp(a, 0.0, 1.0);
        double c = 2.0 * DeterministicMath.Atan2(
            DeterministicMath.Sqrt(a),
            DeterministicMath.Sqrt(1.0 - a));
        return EarthRadiusKm * c;
    }

    /// <summary>
    /// Evaluates the regional weather field at (<paramref name="latDeg"/>,
    /// <paramref name="lonDeg"/>, <paramref name="altMslM"/>) and simulation time
    /// <paramref name="simTimeSec"/>. Strictly deterministic and allocation-free.
    /// </summary>
    public WeatherSample SampleAt(
        double latDeg,
        double lonDeg,
        double altMslM,
        double simTimeSec,
        double groundHeightM = 0.0)
    {
        if (!double.IsFinite(latDeg))
        {
            throw new ArgumentOutOfRangeException(nameof(latDeg), "Latitude must be finite.");
        }

        if (!double.IsFinite(lonDeg))
        {
            throw new ArgumentOutOfRangeException(nameof(lonDeg), "Longitude must be finite.");
        }

        if (!double.IsFinite(altMslM))
        {
            throw new ArgumentOutOfRangeException(nameof(altMslM), "Altitude must be finite.");
        }

        if (!double.IsFinite(simTimeSec))
        {
            throw new ArgumentOutOfRangeException(nameof(simTimeSec), "Simulation time must be finite.");
        }

        if (!double.IsFinite(groundHeightM))
        {
            throw new ArgumentOutOfRangeException(nameof(groundHeightM), "Ground height must be finite.");
        }

        double lat = DeterministicMath.Clamp(latDeg, -90.0, 90.0);
        double lon = WrapLongitudeDeg(lonDeg);
        double agl = altMslM - groundHeightM;
        bool hasDynamics = _dynamics.IsActive && simTimeSec != 0.0;
        double evalLat = lat;
        double evalLon = lon;
        if (hasDynamics)
        {
            _dynamics.AdvectLookup(lat, lon, simTimeSec, out evalLat, out evalLon);
        }

        if (_regions.Length == 0 && !hasDynamics)
        {
            return SampleBaselineOnly(lat, lon, altMslM, agl, simTimeSec, groundHeightM);
        }

        // Pass 1: accumulate region coverage union and weighted influence (zero allocations).
        int activeCount = 0;
        double outsideProduct = 1.0;
        double totalInfluence = 0.0;

        for (int i = 0; i < _regions.Length; i++)
        {
            WeatherRegion region = _regions[i];
            double distKm = GreatCircleDistanceKm(evalLat, evalLon, region.LatDeg, region.LonDeg);
            double falloff = region.FalloffAtDistanceKm(distKm);
            if (falloff <= 0.0)
            {
                continue;
            }

            activeCount++;
            outsideProduct *= 1.0 - falloff;
            totalInfluence += falloff * region.Weight;
        }

        // Fronts and vortex wind reach past the regions, or they would end at an invisible wall.
        if (!hasDynamics && _synopticSystems.Length == 0 && (activeCount == 0 || totalInfluence <= 0.0))
        {
            return SampleBaselineOnly(lat, lon, altMslM, agl, simTimeSec, groundHeightM);
        }

        double regionalShare = totalInfluence > 0.0 ? DeterministicMath.Clamp(1.0 - outsideProduct, 0.0, 1.0) : 0.0;
        double baselineAlpha = 1.0 - regionalShare;

        // Pass 2: blend baseline + active regions with partition-of-unity weights.
        double windEast = 0.0;
        double windNorth = 0.0;
        double turbulence = 0.0;
        double tempOffset = 0.0;
        double airOffset = 0.0;
        double freezingLevel = 0.0;
        double thunderstorm = 0.0;

        bool hasAnyVisibility = _baseVisibilityKm is not null;
        if (!hasAnyVisibility)
        {
            for (int i = 0; i < _regions.Length; i++)
            {
                WeatherRegion region = _regions[i];
                if (region.VisibilityKm is null)
                {
                    continue;
                }

                double distKm = GreatCircleDistanceKm(evalLat, evalLon, region.LatDeg, region.LonDeg);
                if (region.FalloffAtDistanceKm(distKm) > 0.0)
                {
                    hasAnyVisibility = true;
                    break;
                }
            }
        }

        double extinctionSum = 0.0;
        double fogTopNum = 0.0;
        double fogTopDen = 0.0;

        double rainIntensity = 0.0;
        double snowIntensity = 0.0;

        var lowAcc = default(CloudBandAccumulator);
        var midAcc = default(CloudBandAccumulator);
        var highAcc = default(CloudBandAccumulator);

        if (baselineAlpha > 0.0)
        {
            Vec3 baseWind = BaselineWindAt(agl, altMslM);
            windEast += baselineAlpha * baseWind.X;
            windNorth += baselineAlpha * baseWind.Y;

            double baseTurb = WeatherRegion.EvaluateTurbulenceAt(
                _baseSurfaceTurbulence,
                _baseTurbulenceScaleHeightM,
                _baseTurbulenceFloor,
                agl);
            turbulence += baselineAlpha * baseTurb;
            tempOffset += baselineAlpha * _baseTempOffsetC;
            airOffset += baselineAlpha * AirOffsetC(_baseProfile, _baseTempOffsetC, altMslM);

            double baseFreeze = _baseFreezingLevelMslM
                ?? WeatherRegion.DeriveFreezingLevelMslM(_baseTempOffsetC);
            freezingLevel += baselineAlpha * baseFreeze;
            thunderstorm += baselineAlpha * _baseThunderstormActivity;

            if (hasAnyVisibility)
            {
                double vis = _baseVisibilityKm ?? DefaultClearVisibilityKm;
                extinctionSum += baselineAlpha * WeatherVisibility.ExtinctionPerMeter(vis);
            }

            if (_baseHazeTopAglM is not null)
            {
                double baseFogMsl = groundHeightM + _baseHazeTopAglM.Value;
                fogTopNum += baselineAlpha * baseFogMsl;
                fogTopDen += baselineAlpha;
            }

            AccumulatePrecipitation(
                baselineAlpha,
                _baseExplicitPrecipKind,
                _basePrecipIntensity,
                altMslM,
                baseFreeze,
                ref rainIntensity,
                ref snowIntensity);

            lowAcc.Add(baselineAlpha, _baseLowCloud);
            midAcc.Add(baselineAlpha, _baseMidCloud);
            highAcc.Add(baselineAlpha, _baseHighCloud);
        }

        for (int i = 0; i < _regions.Length; i++)
        {
            WeatherRegion region = _regions[i];
            double distKm = GreatCircleDistanceKm(evalLat, evalLon, region.LatDeg, region.LonDeg);
            double falloff = region.FalloffAtDistanceKm(distKm);
            if (falloff <= 0.0)
            {
                continue;
            }

            double alpha = regionalShare * (falloff * region.Weight / totalInfluence);
            if (alpha <= 0.0)
            {
                continue;
            }

            Vec3 regWind = region.WindAt(agl, altMslM);
            windEast += alpha * regWind.X;
            windNorth += alpha * regWind.Y;
            turbulence += alpha * region.TurbulenceAt(agl);
            tempOffset += alpha * region.SurfaceTemperatureOffsetC;
            airOffset += alpha * AirOffsetC(region.Profile, region.SurfaceTemperatureOffsetC, altMslM);

            double regFreeze = region.EffectiveFreezingLevelMslM;
            freezingLevel += alpha * regFreeze;
            thunderstorm += alpha * region.ThunderstormActivity;

            if (hasAnyVisibility)
            {
                double vis = region.VisibilityKm ?? DefaultClearVisibilityKm;
                extinctionSum += alpha * WeatherVisibility.ExtinctionPerMeter(vis);
            }

            if (region.FogTopMslM is not null)
            {
                fogTopNum += alpha * region.FogTopMslM.Value;
                fogTopDen += alpha;
            }
            else if (_baseHazeTopAglM is not null)
            {
                fogTopNum += alpha * (groundHeightM + _baseHazeTopAglM.Value);
                fogTopDen += alpha;
            }

            AccumulatePrecipitation(
                alpha,
                region.ExplicitPrecipitationKind,
                region.PrecipitationIntensity,
                altMslM,
                regFreeze,
                ref rainIntensity,
                ref snowIntensity);

            lowAcc.Add(alpha, region.LowCloud);
            midAcc.Add(alpha, region.MidCloud);
            highAcc.Add(alpha, region.HighCloud);
        }

        CloudLayerSpec lowCloud = lowAcc.Resolve();
        CloudLayerSpec midCloud = midAcc.Resolve();
        CloudLayerSpec highCloud = highAcc.Resolve();

        if (_synopticSystems.Length > 0)
        {
            ApplySynopticModulation(
                evalLat,
                evalLon,
                altMslM,
                agl,
                simTimeSec,
                freezingLevel,
                ref windEast,
                ref windNorth,
                ref lowCloud,
                ref midCloud,
                ref highCloud,
                ref rainIntensity,
                ref snowIntensity,
                ref thunderstorm);
        }

        if (hasDynamics)
        {
            ApplyDynamicsModulation(
                lat,
                lon,
                simTimeSec,
                ref windEast,
                ref windNorth,
                ref turbulence,
                ref tempOffset,
                ref airOffset,
                ref freezingLevel,
                ref lowCloud,
                ref midCloud,
                ref highCloud,
                ref rainIntensity,
                ref snowIntensity,
                ref thunderstorm,
                hasAnyVisibility,
                ref extinctionSum,
                ref fogTopNum,
                ref fogTopDen);
        }

        Vec3 windEnu = new(windEast, windNorth, 0.0);
        double windSpeed = windEnu.Length;
        double windDir = windSpeed > 1e-9
            ? DirectionOf(windEnu)
            : 0.0;

        return BuildSample(
            lat,
            lon,
            altMslM,
            agl,
            simTimeSec,
            windEnu,
            windSpeed,
            windDir,
            DeterministicMath.Clamp(turbulence, 0.0, 1.0),
            hasAnyVisibility && extinctionSum > 0.0
                ? WeatherVisibility.KoschmiederConstant / extinctionSum / 1_000.0
                : null,
            fogTopDen > 0.0 ? fogTopNum / fogTopDen : null,
            tempOffset,
            airOffset,
            freezingLevel,
            lowCloud,
            midCloud,
            highCloud,
            rainIntensity,
            snowIntensity,
            DeterministicMath.Clamp(thunderstorm, 0.0, 1.0),
            activeCount);
    }

    private void ApplySynopticModulation(
        double lat,
        double lon,
        double altMslM,
        double agl,
        double simTimeSec,
        double freezingLevel,
        ref double windEast,
        ref double windNorth,
        ref CloudLayerSpec lowCloud,
        ref CloudLayerSpec midCloud,
        ref CloudLayerSpec highCloud,
        ref double rainIntensity,
        ref double snowIntensity,
        ref double thunderstorm)
    {
        SynopticFieldSample syn = SynopticFieldModel.EvaluateAt(_synopticSystems, lat, lon, simTimeSec);

        // Apply Hellmann vertical shear to the rotating synoptic vortex wind.
        if (syn.VortexWeight > 1e-6)
        {
            double height = agl > 0.0 ? agl : 0.0;
            double effective = height < _baseGradientHeightM ? height : _baseGradientHeightM;
            double shearScale = DeterministicMath.Pow(effective / WeatherPreset.ReferenceHeightM, _baseShearExponent);
            double vEast = syn.VortexWindEastMs * shearScale;
            double vNorth = syn.VortexWindNorthMs * shearScale;
            windEast = DeterministicMath.Lerp(windEast, vEast, syn.VortexWeight);
            windNorth = DeterministicMath.Lerp(windNorth, vNorth, syn.VortexWeight);

            double speedSq = windEast * windEast + windNorth * windNorth;
            const double maxWindMs = 38.0;
            if (speedSq > maxWindMs * maxWindMs)
            {
                double clampScale = maxWindMs / DeterministicMath.Sqrt(speedSq);
                windEast *= clampScale;
                windNorth *= clampScale;
            }
        }

        // Comma-cloud spiral arms & dry-slot / anticyclone clearing reshape all three cloud decks.
        double dryKeep = 1.0 - syn.DrySlotSuppress * 0.88;
        double lowCov = lowCloud.Coverage * dryKeep;
        double midCov = midCloud.Coverage * dryKeep;
        double highCov = highCloud.Coverage * (1.0 - syn.DrySlotSuppress * 0.72);

        bool stormFlagLow = lowCloud.IsStormCell || syn.StormBoost >= 0.42;
        bool stormFlagMid = midCloud.IsStormCell || syn.StormBoost >= 0.42;

        if (syn.CommaCloudAdd > 0.01)
        {
            lowCov = DeterministicMath.Clamp(DeterministicMath.Max(lowCov, syn.CommaCloudAdd * 0.94), 0.0, 1.0);
            midCov = DeterministicMath.Clamp(DeterministicMath.Max(midCov, syn.CommaCloudAdd * 0.86), 0.0, 1.0);
        }

        if (syn.HighCloudAdd > 0.01)
        {
            highCov = DeterministicMath.Clamp(DeterministicMath.Max(highCov, syn.HighCloudAdd * 0.88), 0.0, 1.0);
        }

        lowCloud = lowCov > 0.005
            ? new CloudLayerSpec(
                lowCloud.IsActive ? lowCloud.BaseMslM : 650.0,
                lowCloud.IsActive ? lowCloud.TopMslM : 2_600.0,
                lowCov,
                stormFlagLow)
            : default;

        midCloud = midCov > 0.005
            ? new CloudLayerSpec(
                midCloud.IsActive ? midCloud.BaseMslM : 3_100.0,
                midCloud.IsActive ? midCloud.TopMslM : 6_800.0,
                midCov,
                stormFlagMid)
            : default;

        highCloud = highCov > 0.005
            ? new CloudLayerSpec(
                highCloud.IsActive ? highCloud.BaseMslM : 7_600.0,
                highCloud.IsActive ? highCloud.TopMslM : 9_600.0,
                highCov,
                false)
            : default;

        double precipKeep = 1.0 - syn.DrySlotSuppress * 0.92;
        rainIntensity *= precipKeep;
        snowIntensity *= precipKeep;
        thunderstorm *= precipKeep;

        if (syn.PrecipBandAdd > 0.08)
        {
            bool isSnow = altMslM >= freezingLevel;
            if (isSnow)
            {
                snowIntensity = DeterministicMath.Max(snowIntensity, syn.PrecipBandAdd);
            }
            else
            {
                rainIntensity = DeterministicMath.Max(rainIntensity, syn.PrecipBandAdd);
            }
        }

        if (syn.StormBoost > thunderstorm)
        {
            thunderstorm = syn.StormBoost;
        }
    }

    private void ApplyDynamicsModulation(
        double lat,
        double lon,
        double simTimeSec,
        ref double windEast,
        ref double windNorth,
        ref double turbulence,
        ref double tempOffset,
        ref double airOffset,
        ref double freezingLevel,
        ref CloudLayerSpec lowCloud,
        ref CloudLayerSpec midCloud,
        ref CloudLayerSpec highCloud,
        ref double rainIntensity,
        ref double snowIntensity,
        ref double thunderstorm,
        bool hasAnyVisibility,
        ref double extinctionSum,
        ref double fogTopNum,
        ref double fogTopDen)
    {
        DynamicsModulation mod = _dynamics.EvaluateModulation(lat, lon, simTimeSec);

        const double maxWindMs = 38.0;
        RegionalWeatherDynamics.ApplyWind(windEast, windNorth, in mod, maxWindMs, out windEast, out windNorth);

        turbulence = DeterministicMath.Clamp(turbulence * mod.WindSpeedScale, 0.0, 1.0);
        tempOffset += mod.TempDeltaC;
        airOffset += mod.TempDeltaC;
        // ISA lapse rate is 6.5 C per 1,000 m (~153.85 m/C).
        freezingLevel = DeterministicMath.Max(0.0, freezingLevel + mod.TempDeltaC * 153.84615384615384);

        lowCloud = ModulateDeck(lowCloud, in mod);
        midCloud = ModulateDeck(midCloud, in mod);
        highCloud = ModulateDeck(highCloud, in mod);

        rainIntensity = DeterministicMath.Clamp(rainIntensity * mod.PrecipScale, 0.0, 1.0);
        snowIntensity = DeterministicMath.Clamp(snowIntensity * mod.PrecipScale, 0.0, 1.0);
        thunderstorm = DeterministicMath.Clamp(thunderstorm * mod.StormScale, 0.0, 1.0);

        if (hasAnyVisibility && extinctionSum > 0.0)
        {
            double effectiveVisScale = mod.VisibilityScale;
            double currentVisKm = WeatherVisibility.KoschmiederConstant / extinctionSum / 1_000.0;
            if (currentVisKm < 12.0 && mod.FogBurnoffFactor > 0.0)
            {
                double fogWeight = DeterministicMath.Clamp((12.0 - currentVisKm) / 10.0, 0.0, 1.0);
                effectiveVisScale *= 1.0 + mod.FogBurnoffFactor * fogWeight * 4.5;
            }

            double adjustedVisKm = DeterministicMath.Clamp(currentVisKm * effectiveVisScale, 0.2, 120.0);
            extinctionSum = WeatherVisibility.ExtinctionPerMeter(adjustedVisKm);
        }

        if (fogTopDen > 0.0 && mod.FogBurnoffFactor > 0.0)
        {
            double avgFogTop = fogTopNum / fogTopDen;
            double lifted = avgFogTop * (1.0 + mod.FogBurnoffFactor * 0.35);
            fogTopNum = lifted * fogTopDen;
        }
    }

    private static CloudLayerSpec ModulateDeck(CloudLayerSpec deck, in DynamicsModulation mod)
    {
        if (!deck.IsActive)
        {
            return default;
        }

        double newCov = RegionalWeatherDynamics.ApplyCloudCoverage(deck.Coverage, deck.BaseMslM, in mod);
        if (newCov <= 0.005)
        {
            return default;
        }

        return new CloudLayerSpec(deck.BaseMslM, deck.TopMslM, newCov, deck.IsStormCell);
    }

    private WeatherSample SampleBaselineOnly(
        double lat,
        double lon,
        double altMslM,
        double agl,
        double simTimeSec,
        double groundHeightM)
    {
        Vec3 windEnu = BaselineWindAt(agl, altMslM);
        double windSpeed = windEnu.Length;
        double windDir = windSpeed <= 1e-9 ? 0.0
            : _baseProfile is null ? _baseWindDirectionDeg
            : DirectionOf(windEnu);

        double turbulence = WeatherRegion.EvaluateTurbulenceAt(
            _baseSurfaceTurbulence,
            _baseTurbulenceScaleHeightM,
            _baseTurbulenceFloor,
            agl);

        double freezingLevel = _baseFreezingLevelMslM
            ?? WeatherRegion.DeriveFreezingLevelMslM(_baseTempOffsetC);

        double? fogTopMslM = _baseHazeTopAglM is null
            ? null
            : groundHeightM + _baseHazeTopAglM.Value;

        double rainIntensity = 0.0;
        double snowIntensity = 0.0;
        AccumulatePrecipitation(
            1.0,
            _baseExplicitPrecipKind,
            _basePrecipIntensity,
            altMslM,
            freezingLevel,
            ref rainIntensity,
            ref snowIntensity);

        return BuildSample(
            lat,
            lon,
            altMslM,
            agl,
            simTimeSec,
            windEnu,
            windSpeed,
            windDir,
            turbulence,
            _baseVisibilityKm,
            fogTopMslM,
            _baseTempOffsetC,
            AirOffsetC(_baseProfile, _baseTempOffsetC, altMslM),
            freezingLevel,
            _baseLowCloud,
            _baseMidCloud,
            _baseHighCloud,
            rainIntensity,
            snowIntensity,
            _baseThunderstormActivity,
            activeRegionCount: 0);
    }

    /// <summary>Two states of a <see cref="WeatherTimeline"/> at the same place, blended like two regions.</summary>
    internal static WeatherSample Mix(in WeatherSample a, in WeatherSample b, double share)
    {
        double rest = 1.0 - share;
        Vec3 wind = a.WindVelocityEnu * rest + b.WindVelocityEnu * share;
        double speed = wind.Length;
        double? visibilityKm = null;
        if (a.VisibilityKm is not null || b.VisibilityKm is not null)
        {
            double extinction = rest * WeatherVisibility.ExtinctionPerMeter(a.VisibilityKm ?? DefaultClearVisibilityKm)
                + share * WeatherVisibility.ExtinctionPerMeter(b.VisibilityKm ?? DefaultClearVisibilityKm);
            visibilityKm = extinction > 0.0 ? WeatherVisibility.KoschmiederConstant / extinction / 1_000.0 : null;
        }

        double? fogTop = a.FogTopMslM is { } fa && b.FogTopMslM is { } fb ? rest * fa + share * fb : a.FogTopMslM ?? b.FogTopMslM;
        var low = default(CloudBandAccumulator);
        var mid = default(CloudBandAccumulator);
        var high = default(CloudBandAccumulator);
        low.Add(rest, a.LowCloud);
        low.Add(share, b.LowCloud);
        mid.Add(rest, a.MidCloud);
        mid.Add(share, b.MidCloud);
        high.Add(rest, a.HighCloud);
        high.Add(share, b.HighCloud);
        return BuildSample(
            a.LatitudeDeg, a.LongitudeDeg, a.AltitudeMslM, a.AltitudeAglM, simTimeSec: 0.0,
            wind, speed, speed > 1e-9 ? DirectionOf(wind) : 0.0,
            rest * a.TurbulenceIntensity + share * b.TurbulenceIntensity, visibilityKm, fogTop,
            rest * a.SurfaceTemperatureOffsetC + share * b.SurfaceTemperatureOffsetC,
            rest * a.TemperatureK + share * b.TemperatureK - Isa.Temperature(a.AltitudeMslM),
            rest * a.FreezingLevelMslM + share * b.FreezingLevelMslM,
            low.Resolve(), mid.Resolve(), high.Resolve(),
            rest * a.RainIntensity + share * b.RainIntensity, rest * a.SnowIntensity + share * b.SnowIntensity,
            rest * a.ThunderstormActivity + share * b.ThunderstormActivity, activeRegionCount: 0) with
        {
            LightningIntensity = rest * a.LightningIntensity + share * b.LightningIntensity,
        };
    }

    private Vec3 BaselineWindAt(double agl, double altMslM)
    {
        Vec3 surface = WeatherRegion.EvaluateWindAt(
            _baseWindSpeedMs, _baseWindDirectionDeg, _baseShearExponent, _baseGradientHeightM, agl);
        return _baseProfile?.BlendWind(surface, agl, altMslM, _baseGradientHeightM) ?? surface;
    }

    private static double DirectionOf(Vec3 wind) =>
        WeatherRegion.NormalizeDirection(DeterministicMath.Atan2(-wind.X, -wind.Y) / DeterministicMath.DegToRad);

    // Difference between the air at a height and the standard atmosphere.
    private static double AirOffsetC(WeatherProfile? profile, double surfaceOffsetC, double altMslM) =>
        profile is null ? surfaceOffsetC : profile.SampleAt(altMslM).TemperatureC + 273.15 - Isa.Temperature(altMslM);

    private static WeatherSample BuildSample(
        double lat,
        double lon,
        double altMslM,
        double agl,
        double simTimeSec,
        Vec3 windEnu,
        double windSpeed,
        double windDir,
        double turbulence,
        double? visibilityKm,
        double? fogTopMslM,
        double tempOffsetC,
        double airOffsetC,
        double freezingLevelMslM,
        CloudLayerSpec lowCloud,
        CloudLayerSpec midCloud,
        CloudLayerSpec highCloud,
        double rainIntensity,
        double snowIntensity,
        double thunderstormActivity,
        int activeRegionCount)
    {
        double tempK = DeterministicMath.Max(100.0, Isa.Temperature(altMslM) + airOffsetC);

        double totalCloudCoverage = 1.0
            - (1.0 - lowCloud.Coverage)
            * (1.0 - midCloud.Coverage)
            * (1.0 - highCloud.Coverage);
        totalCloudCoverage = DeterministicMath.Clamp(totalCloudCoverage, 0.0, 1.0);

        double lowestBase = double.PositiveInfinity;
        double highestTop = 0.0;
        bool hasStormCell = false;

        if (lowCloud.IsActive)
        {
            lowestBase = DeterministicMath.Min(lowestBase, lowCloud.BaseMslM);
            highestTop = DeterministicMath.Max(highestTop, lowCloud.TopMslM);
            hasStormCell |= lowCloud.IsStormCell;
        }

        if (midCloud.IsActive)
        {
            lowestBase = DeterministicMath.Min(lowestBase, midCloud.BaseMslM);
            highestTop = DeterministicMath.Max(highestTop, midCloud.TopMslM);
            hasStormCell |= midCloud.IsStormCell;
        }

        if (highCloud.IsActive)
        {
            lowestBase = DeterministicMath.Min(lowestBase, highCloud.BaseMslM);
            highestTop = DeterministicMath.Max(highestTop, highCloud.TopMslM);
            hasStormCell |= highCloud.IsStormCell;
        }

        if (!double.IsFinite(lowestBase))
        {
            lowestBase = 0.0;
        }

        rainIntensity = DeterministicMath.Clamp(rainIntensity, 0.0, 1.0);
        snowIntensity = DeterministicMath.Clamp(snowIntensity, 0.0, 1.0);
        double precipIntensity = DeterministicMath.Clamp(rainIntensity + snowIntensity, 0.0, 1.0);

        PrecipitationKind precipKind;
        if (precipIntensity <= 1e-6)
        {
            precipIntensity = 0.0;
            rainIntensity = 0.0;
            snowIntensity = 0.0;
            precipKind = PrecipitationKind.None;
        }
        else
        {
            precipKind = snowIntensity >= rainIntensity
                ? PrecipitationKind.Snow
                : PrecipitationKind.Rain;
        }

        double lightning = ComputeLightningIntensity(lat, lon, simTimeSec, thunderstormActivity);

        return new WeatherSample(
            LatitudeDeg: lat,
            LongitudeDeg: lon,
            AltitudeMslM: altMslM,
            AltitudeAglM: agl,
            WindVelocityEnu: windEnu,
            WindSpeedMs: windSpeed,
            WindDirectionDeg: windDir,
            TurbulenceIntensity: turbulence,
            VisibilityKm: visibilityKm,
            FogTopMslM: fogTopMslM,
            SurfaceTemperatureOffsetC: tempOffsetC,
            TemperatureK: tempK,
            FreezingLevelMslM: freezingLevelMslM,
            LowCloud: lowCloud,
            MidCloud: midCloud,
            HighCloud: highCloud,
            TotalCloudCoverage: totalCloudCoverage,
            LowestCloudBaseMslM: lowestBase,
            HighestCloudTopMslM: highestTop,
            HasStormCell: hasStormCell,
            PrecipitationKind: precipKind,
            PrecipitationIntensity: precipIntensity,
            RainIntensity: rainIntensity,
            SnowIntensity: snowIntensity,
            ThunderstormActivity: thunderstormActivity,
            LightningIntensity: lightning,
            ActiveRegionCount: activeRegionCount);
    }

    private static void AccumulatePrecipitation(
        double alpha,
        PrecipitationKind? explicitKind,
        double intensity,
        double altMslM,
        double freezingLevelMslM,
        ref double rainIntensity,
        ref double snowIntensity)
    {
        if (intensity <= 0.0 || alpha <= 0.0)
        {
            return;
        }

        PrecipitationKind resolved = explicitKind
            ?? (altMslM >= freezingLevelMslM ? PrecipitationKind.Snow : PrecipitationKind.Rain);

        if (resolved == PrecipitationKind.Snow)
        {
            snowIntensity += alpha * intensity;
        }
        else if (resolved == PrecipitationKind.Rain)
        {
            rainIntensity += alpha * intensity;
        }
    }

    internal static double ComputeLightningIntensity(
        double latDeg,
        double lonDeg,
        double simTimeSec,
        double thunderstormActivity)
    {
        if (thunderstormActivity <= 0.0)
        {
            return 0.0;
        }

        double wrappedLon = WrapLongitudeDeg(lonDeg);
        double spatialPhase = latDeg * 0.37 + wrappedLon * (30.0 * DeterministicMath.DegToRad);
        double waveA = DeterministicMath.Sin(simTimeSec * 2.3 + spatialPhase);
        double waveB = DeterministicMath.Sin(simTimeSec * 5.7 + spatialPhase * 1.9);
        double combined = 0.5 * (waveA * waveB + 1.0);
        // Raise to a sharp peak so lightning flashes briefly rather than glowing continuously.
        double flash = combined * combined;
        flash *= flash;
        return DeterministicMath.Clamp(flash * thunderstormActivity, 0.0, 1.0);
    }

    /// <summary>Wraps a longitude delta (degrees) across the <c>±180°</c> Antimeridian into <c>[-180, 180]</c>.</summary>
    public static double WrapDeltaLonDeg(double dLonDeg) =>
        World.GlobalBiomeModel.WrapDeltaLonDeg(dLonDeg);

    private static double WrapLongitudeDeg(double lonDeg) =>
        World.GlobalBiomeModel.WrapLonDeg(lonDeg);

    private static double WrapLongitudeDeltaDeg(double dLonDeg) =>
        World.GlobalBiomeModel.WrapDeltaLonDeg(dLonDeg);

    private struct CloudBandAccumulator
    {
        private double _coverageSum;
        private double _baseWeightedSum;
        private double _topWeightedSum;
        private double _stormWeightedSum;
        private double _geometryWeightSum;

        public void Add(double alpha, CloudLayerSpec layer)
        {
            if (alpha <= 0.0 || layer.Coverage <= 0.0)
            {
                return;
            }

            double w = alpha * layer.Coverage;
            _coverageSum += w;
            _baseWeightedSum += w * layer.BaseMslM;
            _topWeightedSum += w * layer.TopMslM;
            if (layer.IsStormCell)
            {
                _stormWeightedSum += w;
            }

            _geometryWeightSum += w;
        }

        public readonly CloudLayerSpec Resolve()
        {
            if (_coverageSum <= 1e-6 || _geometryWeightSum <= 0.0)
            {
                return default;
            }

            double coverage = DeterministicMath.Clamp(_coverageSum, 0.0, 1.0);
            double baseMsl = _baseWeightedSum / _geometryWeightSum;
            double topMsl = _topWeightedSum / _geometryWeightSum;
            if (topMsl < baseMsl)
            {
                topMsl = baseMsl;
            }

            bool isStorm = (_stormWeightedSum / _geometryWeightSum) >= 0.5;
            return new CloudLayerSpec(baseMsl, topMsl, coverage, isStorm);
        }
    }
}
