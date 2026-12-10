using System;

namespace IronSkies.Game;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model for 1944 atmospheric AA flak barrages
/// and night air-raid searchlight beams.
///
/// <para>Strictly visual-only atmosphere: exerts zero aerodynamic or damage effects on any
/// aircraft. Preserves strict midday invariance (<c>sunElevationDeg &gt;= +3°</c> or <c>NaN</c>
/// yields searchlight factor strictly <c>0.0f</c>).</para>
/// </summary>
public static class FlakAndSearchlightModel
{
    public const int MaxActiveFlakPuffs = 48;
    public const int MaxActiveSearchlights = 10;

    public const float SearchlightDuskStartDeg = 3.0f;
    public const float SearchlightFullNightDeg = -5.0f;

    public const float FlakLifetimeSeconds = 15.5f;
    public const float FlakCycleSeconds = 16.0f;
    public const float FlakFlashDurationSeconds = 0.14f;
    public const float FlakMinRadiusM = 4.0f;
    public const float FlakMaxRadiusM = 19.0f;
    public const float FlakMinClearanceM = 55.0f;
    public const float FlakMaxClearanceM = 220.0f;
    public const float FlakMinGroundClearanceM = 65.0f;

    public const float SearchlightMinElevationDeg = 35.0f;
    public const float SearchlightMaxElevationDeg = 82.0f;
    public const float SearchlightMinLengthM = 3500.0f;
    public const float SearchlightMaxLengthM = 5500.0f;
    public const float SearchlightMinHalfAngleDeg = 1.8f;
    public const float SearchlightMaxHalfAngleDeg = 2.6f;
    public const float SearchlightBaseRadiusM = 0.9f;
    public const double SearchlightGridCellSizeM = 2400.0;
    public const float SearchlightProjectorLiftM = 1.8f;
    public const float SearchlightProjectorDiameterM = 3.2f;

    private const float DegToRad = MathF.PI / 180.0f;
    private const float TwoPi = MathF.PI * 2.0f;

    /// <summary>
    /// Active aerial/ground target anchor around which deterministic heavy AA flak salvos burst.
    /// Coordinates are theatre-local ENU metres (East, North, Altitude MSL).
    /// </summary>
    public readonly record struct FlakAnchor(
        double EastM,
        double NorthM,
        double AltitudeM,
        double VelEastMs = 0.0,
        double VelNorthMs = 0.0,
        double VelUpMs = 0.0,
        float RadiusScale = 1.0f,
        uint Seed = 0u);

    /// <summary>
    /// Pure lifecycle evaluation of a single AA flak burst at a given age (value type, 0 B alloc).
    /// </summary>
    public readonly record struct FlakLifecycleSample(
        float AgeSeconds,
        float AgeNorm,
        float RadiusM,
        float FlashIntensity,
        float Opacity,
        float DriftEastM,
        float DriftNorthM,
        float ThermalRiseM,
        bool Active)
    {
        public static readonly FlakLifecycleSample Inactive = default;
    }

    /// <summary>
    /// Evaluated world-space AA flak puff sample (value type, 0 B alloc).
    /// </summary>
    public readonly record struct FlakBurstSample(
        double EastM,
        double NorthM,
        double AltitudeM,
        float AgeSeconds,
        float AgeNorm,
        float RadiusM,
        float FlashIntensity,
        float Opacity,
        float Seed,
        bool Active)
    {
        public static readonly FlakBurstSample Inactive = default;
    }

    /// <summary>
    /// Deterministic ground-seated searchlight battery site in theatre-local ENU metres.
    /// </summary>
    public readonly record struct SearchlightAnchor(
        double EastM,
        double NorthM,
        double GroundAltitudeM,
        uint Seed);

    /// <summary>
    /// Evaluated volumetric air-raid searchlight cone sample in local ENU coordinates (value type, 0 B alloc).
    /// </summary>
    public readonly record struct SearchlightBeamSample(
        double BaseEastM,
        double BaseNorthM,
        double BaseAltitudeM,
        float DirEast,
        float DirNorth,
        float DirUp,
        float LengthM,
        float BaseRadiusM,
        float TipRadiusM,
        float Intensity,
        float PhaseSeed,
        bool Active)
    {
        public static readonly SearchlightBeamSample Inactive = default;
    }

    /// <summary>
    /// Smooth C1 dusk-to-night gate in <c>[0, 1]</c>: strictly <c>0.0f</c> for
    /// <paramref name="sunElevationDeg"/> <c>&gt;= +3.0°</c> or non-finite (<c>NaN</c>/∞),
    /// ramping smoothly down to <c>1.0f</c> at <c>&lt;= -5.0°</c>.
    /// </summary>
    public static float ComputeSearchlightFactor(float sunElevationDeg)
    {
        if (!float.IsFinite(sunElevationDeg) || sunElevationDeg >= SearchlightDuskStartDeg)
        {
            return 0.0f;
        }

        if (sunElevationDeg <= SearchlightFullNightDeg)
        {
            return 1.0f;
        }

        float t = (SearchlightDuskStartDeg - sunElevationDeg)
            / (SearchlightDuskStartDeg - SearchlightFullNightDeg);
        t = Math.Clamp(t, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    /// <summary>
    /// Evaluates a single heavy 88 mm / 3.7-inch AA flak burst lifecycle at <paramref name="ageSeconds"/>:
    /// sharp incandescent flash in <c>0..0.14 s</c> (<c>1.0 -&gt; 0.0</c>), rapid initial blast bloom
    /// expanding from <c>4 m -&gt; 19 m</c>, gentle downwind drift, and buoyant thermal rise.
    /// Returns <see cref="FlakLifecycleSample.Inactive"/> outside <c>[0, FlakLifetimeSeconds)</c>
    /// or on non-finite inputs.
    /// </summary>
    public static FlakLifecycleSample EvaluateFlakLifecycle(
        float ageSeconds,
        float seed,
        float windEastMs,
        float windNorthMs)
    {
        if (!float.IsFinite(ageSeconds)
            || ageSeconds < 0.0f
            || ageSeconds >= FlakLifetimeSeconds)
        {
            return FlakLifecycleSample.Inactive;
        }

        float s = float.IsFinite(seed) ? Fract(seed) : 0.0f;
        float we = float.IsFinite(windEastMs) ? Math.Clamp(windEastMs, -35.0f, 35.0f) : 0.0f;
        float wn = float.IsFinite(windNorthMs) ? Math.Clamp(windNorthMs, -35.0f, 35.0f) : 0.0f;

        float ageNorm = Math.Clamp(ageSeconds / FlakLifetimeSeconds, 0.0f, 1.0f);

        // Crisp brief incandescent amber-orange / white-hot detonation core (~0.12-0.14 s).
        float flash = 0.0f;
        if (ageSeconds < FlakFlashDurationSeconds)
        {
            float u = ageSeconds / FlakFlashDurationSeconds;
            float rise = ageSeconds < 0.012f ? (0.55f + 0.45f * (ageSeconds / 0.012f)) : 1.0f;
            float decay = (1.0f - u) * (1.0f - u) * (1.0f - 0.25f * u);
            flash = Math.Clamp(rise * decay, 0.0f, 1.0f);
        }

        // Explosive initial bloom (0..0.8 s) followed by turbulent smoke cloud expansion (4 m -> 19 m).
        float blastBloom = 1.0f - MathF.Exp(-ageSeconds * 3.1f);
        float slowExpand = MathF.Pow(ageNorm, 0.58f);
        float sizeVariation = 0.88f + 0.24f * s;
        float baseRadius = FlakMinRadiusM
            + (FlakMaxRadiusM - FlakMinRadiusM) * (0.42f * blastBloom + 0.58f * slowExpand);
        float radiusM = Math.Clamp(baseRadius * sizeVariation, FlakMinRadiusM * 0.85f, FlakMaxRadiusM * 1.15f);

        // Dense charcoal cordite puff early, dispersing smoothly across the final 45% of its life.
        float fadeIn = ageSeconds < 0.04f ? (0.72f + 0.28f * (ageSeconds / 0.04f)) : 1.0f;
        float fadeOut = 1.0f - SmoothStep(0.54f, 1.0f, ageNorm);
        float opacity = Math.Clamp(fadeIn * fadeOut * (0.86f + 0.14f * s), 0.0f, 1.0f);

        // Gentle downwind drift & buoyant thermal rise.
        float driftEast = we * ageSeconds;
        float driftNorth = wn * ageSeconds;
        float thermalRise = 2.5f * MathF.Sqrt(ageSeconds) * (0.85f + 0.30f * s);

        return new FlakLifecycleSample(
            AgeSeconds: ageSeconds,
            AgeNorm: ageNorm,
            RadiusM: radiusM,
            FlashIntensity: flash,
            Opacity: opacity,
            DriftEastM: driftEast,
            DriftNorthM: driftNorth,
            ThermalRiseM: thermalRise,
            Active: opacity > 1e-4f || flash > 1e-4f);
    }

    /// <summary>
    /// Schedules deterministic staggered heavy AA flak salvos around active <paramref name="anchors"/>
    /// into caller-provided <paramref name="output"/> without allocating.
    /// Bursts are placed at safe radial clearances (<c>55..220 m</c>) around anchor paths, drift
    /// downwind over their <c>15.5 s</c> lifecycle, and stay bounded by <see cref="MaxActiveFlakPuffs"/>.
    /// </summary>
    public static int EvaluateFlakBarrage(
        ReadOnlySpan<FlakAnchor> anchors,
        double timeSec,
        float windEastMs,
        float windNorthMs,
        double minAltitudeM,
        Span<FlakBurstSample> output)
    {
        if (anchors.IsEmpty || output.IsEmpty || !double.IsFinite(timeSec))
        {
            return 0;
        }

        int maxSlots = Math.Min(output.Length, MaxActiveFlakPuffs);
        if (maxSlots <= 0)
        {
            return 0;
        }

        double floorAlt = double.IsFinite(minAltitudeM) ? minAltitudeM : FlakMinGroundClearanceM;

        // 4-gun AA battery salvo cadence: up to 12 salvos x 4 guns = 48 staggered bursts.
        int desiredSlots = anchors.Length >= 3
            ? Math.Min(maxSlots, 44)
            : Math.Min(maxSlots, 36);
        int salvoCount = Math.Max(1, desiredSlots / 4);
        int totalSlots = Math.Min(maxSlots, salvoCount * 4);

        int written = 0;
        for (int slot = 0; slot < totalSlots && written < maxSlots; slot++)
        {
            int anchorIdx = slot % anchors.Length;
            FlakAnchor anchor = anchors[anchorIdx];
            if (!double.IsFinite(anchor.EastM)
                || !double.IsFinite(anchor.NorthM)
                || !double.IsFinite(anchor.AltitudeM))
            {
                continue;
            }

            int salvoIdx = slot >> 2;
            int gunIdx = slot & 3;

            // Stagger salvos evenly across the cycle; 4 guns within each salvo fire within ~0.18 s
            // so heavy AA bursts ripple authentically across the sky with fresh orange flash cores.
            uint slotSeed = HashU32((uint)(slot + 1) * 0x9E3779B9u ^ anchor.Seed ^ 0xA53C9E21u);
            float gunJitter = HashToUnitFloat(slotSeed) * 0.16f;
            float phaseOffset = ((salvoIdx + 0.15f) / salvoCount) * FlakCycleSeconds + gunIdx * 0.045f + gunJitter;

            double shiftedTime = timeSec + phaseOffset;
            double cycleIndexD = Math.Floor(shiftedTime / FlakCycleSeconds);
            float age = (float)(shiftedTime - cycleIndexD * FlakCycleSeconds);
            if (age < 0.0f || age >= FlakLifetimeSeconds)
            {
                continue;
            }

            uint cycleHash = HashU32(slotSeed ^ (uint)((long)cycleIndexD * 0x45D9F3Bu));
            float seedUnit = HashToUnitFloat(cycleHash);
            float angleUnit = HashToUnitFloat(HashU32(cycleHash ^ 0x27D4EB2Du));
            float radialUnit = HashToUnitFloat(HashU32(cycleHash ^ 0x165667B1u));
            float altUnit = HashToUnitFloat(HashU32(cycleHash ^ 0x85EBCA6Bu));
            float leadUnit = HashToUnitFloat(HashU32(cycleHash ^ 0xC2B2AE35u));

            FlakLifecycleSample life = EvaluateFlakLifecycle(age, seedUnit, windEastMs, windNorthMs);
            if (!life.Active)
            {
                continue;
            }

            float radiusScale = float.IsFinite(anchor.RadiusScale)
                ? Math.Clamp(anchor.RadiusScale, 0.5f, 2.5f)
                : 1.0f;

            // Safe clearance offset (55..220 m radial) framing the formation without point-blank camera blocks.
            float theta = angleUnit * TwoPi;
            float radialDist = (FlakMinClearanceM + (FlakMaxClearanceM - FlakMinClearanceM) * radialUnit) * radiusScale;
            double offEast = MathF.Cos(theta) * radialDist;
            double offNorth = MathF.Sin(theta) * radialDist;
            double offAlt = (-50.0 + 125.0 * altUnit) * Math.Min(radiusScale, 1.4f);

            // Backtrack moving anchors to detonation time with a realistic forward AA lead (~1.5..3.4 s)
            // so fresh bursts pop ahead/abeam of bombers and aging smoke clouds trail naturally behind them.
            double ve = double.IsFinite(anchor.VelEastMs) ? Math.Clamp(anchor.VelEastMs, -300.0, 300.0) : 0.0;
            double vn = double.IsFinite(anchor.VelNorthMs) ? Math.Clamp(anchor.VelNorthMs, -300.0, 300.0) : 0.0;
            double vu = double.IsFinite(anchor.VelUpMs) ? Math.Clamp(anchor.VelUpMs, -120.0, 120.0) : 0.0;

            double leadSec = 1.4 + 2.2 * leadUnit;
            double relTime = leadSec - age;

            double east = anchor.EastM + ve * relTime + offEast + life.DriftEastM;
            double north = anchor.NorthM + vn * relTime + offNorth + life.DriftNorthM;
            double alt = Math.Max(floorAlt, anchor.AltitudeM + vu * relTime + offAlt + life.ThermalRiseM);

            output[written++] = new FlakBurstSample(
                EastM: east,
                NorthM: north,
                AltitudeM: alt,
                AgeSeconds: life.AgeSeconds,
                AgeNorm: life.AgeNorm,
                RadiusM: life.RadiusM,
                FlashIntensity: life.FlashIntensity,
                Opacity: life.Opacity,
                Seed: seedUnit,
                Active: true);
        }

        return written;
    }

    /// <summary>
    /// Computes the deterministic world-space position and seed for a searchlight grid cell
    /// <c>(cellX, cellY)</c> in theatre-local ENU metres.
    /// </summary>
    public static void ComputeSearchlightCellSite(
        int cellX,
        int cellY,
        out double eastM,
        out double northM,
        out uint seed,
        out bool preferredSite)
    {
        uint h = HashCell(cellX, cellY);
        seed = h;
        float fx = 0.18f + 0.64f * HashToUnitFloat(HashU32(h ^ 0x51F3A119u));
        float fy = 0.18f + 0.64f * HashToUnitFloat(HashU32(h ^ 0x9E3779B9u));
        eastM = (cellX + fx) * SearchlightGridCellSizeM;
        northM = (cellY + fy) * SearchlightGridCellSizeM;
        preferredSite = HashToUnitFloat(HashU32(h ^ 0x3C6EF372u)) < 0.58f;
    }

    /// <summary>
    /// Evaluates a single ground-seated air-raid searchlight beam with smooth coupled Lissajous
    /// azimuth/elevation sweeps (<c>35°..82°</c> above horizon, <c>3,500..5,500 m</c> length,
    /// <c>1.8°..2.6°</c> cone half-angle) and optional subtle convergence toward a passing night
    /// formation. Returns <see cref="SearchlightBeamSample.Inactive"/> whenever
    /// <paramref name="sunElevationDeg"/> <c>&gt;= +3°</c> or non-finite.
    /// </summary>
    public static SearchlightBeamSample EvaluateSearchlightBeam(
        in SearchlightAnchor anchor,
        double timeSec,
        float sunElevationDeg,
        bool hasTarget = false,
        double targetEastM = 0.0,
        double targetNorthM = 0.0,
        double targetAltitudeM = 0.0)
    {
        float nightFactor = ComputeSearchlightFactor(sunElevationDeg);
        if (nightFactor <= 0.0f)
        {
            return SearchlightBeamSample.Inactive;
        }

        if (!double.IsFinite(anchor.EastM)
            || !double.IsFinite(anchor.NorthM)
            || !double.IsFinite(anchor.GroundAltitudeM)
            || !double.IsFinite(timeSec))
        {
            return SearchlightBeamSample.Inactive;
        }

        float t = WrapTimeSec(timeSec);
        uint s0 = HashU32(anchor.Seed ^ 0x6C8E9CF5u);
        uint s1 = HashU32(s0 ^ 0x27D4EB2Du);
        uint s2 = HashU32(s1 ^ 0x165667B1u);
        uint s3 = HashU32(s2 ^ 0x85EBCA6Bu);

        float u0 = HashToUnitFloat(s0);
        float u1 = HashToUnitFloat(s1);
        float u2 = HashToUnitFloat(s2);
        float u3 = HashToUnitFloat(s3);

        // Slow, stately WW2 carbon-arc searchlight sweep (coupled Lissajous azimuth + elevation).
        float baseAz = u0 * TwoPi;
        float wAz1 = 0.11f + 0.09f * u1;
        float wAz2 = 0.055f + 0.05f * u2;
        float az = baseAz
            + 0.92f * MathF.Sin(t * wAz1 + u2 * TwoPi)
            + 0.38f * MathF.Cos(t * wAz2 + u3 * TwoPi);

        float wEl1 = 0.085f + 0.075f * u2;
        float wEl2 = 0.045f + 0.04f * u3;
        float elWave = 0.50f
            + 0.34f * MathF.Sin(t * wEl1 + u0 * TwoPi)
            + 0.14f * MathF.Cos(t * wEl2 + u1 * TwoPi);
        float elevDeg = SearchlightMinElevationDeg
            + (SearchlightMaxElevationDeg - SearchlightMinElevationDeg) * Math.Clamp(elWave, 0.0f, 1.0f);

        // Subtle radar/acoustic convergence toward passing night bomber formations.
        if (hasTarget
            && double.IsFinite(targetEastM)
            && double.IsFinite(targetNorthM)
            && double.IsFinite(targetAltitudeM))
        {
            double de = targetEastM - anchor.EastM;
            double dn = targetNorthM - anchor.NorthM;
            double du = targetAltitudeM - (anchor.GroundAltitudeM + SearchlightProjectorLiftM);
            double horizDist = Math.Sqrt(de * de + dn * dn);
            if (horizDist >= 250.0 && horizDist <= 14_000.0 && du >= 120.0)
            {
                float tgtAz = MathF.Atan2((float)de, (float)dn);
                float tgtElevDeg = Math.Clamp(
                    MathF.Atan2((float)du, (float)horizDist) / DegToRad,
                    SearchlightMinElevationDeg,
                    SearchlightMaxElevationDeg);

                float rangeWeight = 1.0f - SmoothStep(4500.0f, 14_000.0f, (float)horizDist);
                float trackPulse = 0.45f + 0.55f * (0.5f + 0.5f * MathF.Sin(t * (0.14f + 0.08f * u3) + u1 * TwoPi));
                float blend = Math.Clamp(rangeWeight * trackPulse * 0.72f, 0.0f, 0.72f);

                az = LerpAngle(az, tgtAz, blend);
                elevDeg = elevDeg + (tgtElevDeg - elevDeg) * blend;
            }
        }

        elevDeg = Math.Clamp(elevDeg, SearchlightMinElevationDeg, SearchlightMaxElevationDeg);
        float elevRad = elevDeg * DegToRad;
        float cosEl = MathF.Cos(elevRad);
        float sinEl = MathF.Sin(elevRad);

        float dirEast = MathF.Sin(az) * cosEl;
        float dirNorth = MathF.Cos(az) * cosEl;
        float dirUp = sinEl;

        // Re-normalize to guard against any float drift.
        float invLen = 1.0f / MathF.Sqrt(dirEast * dirEast + dirNorth * dirNorth + dirUp * dirUp);
        dirEast *= invLen;
        dirNorth *= invLen;
        dirUp *= invLen;

        float lengthM = SearchlightMinLengthM + (SearchlightMaxLengthM - SearchlightMinLengthM) * u1;
        float halfAngleDeg = SearchlightMinHalfAngleDeg + (SearchlightMaxHalfAngleDeg - SearchlightMinHalfAngleDeg) * u2;
        float tipRadiusM = SearchlightBaseRadiusM + lengthM * MathF.Tan(halfAngleDeg * DegToRad);
        float intensity = nightFactor * (0.78f + 0.22f * u3);

        return new SearchlightBeamSample(
            BaseEastM: anchor.EastM,
            BaseNorthM: anchor.NorthM,
            BaseAltitudeM: anchor.GroundAltitudeM + SearchlightProjectorLiftM,
            DirEast: dirEast,
            DirNorth: dirNorth,
            DirUp: dirUp,
            LengthM: lengthM,
            BaseRadiusM: SearchlightBaseRadiusM,
            TipRadiusM: tipRadiusM,
            Intensity: intensity,
            PhaseSeed: u0,
            Active: intensity > 1e-4f);
    }

    public static uint HashCell(int cellX, int cellY)
    {
        unchecked
        {
            uint x = (uint)cellX * 0x27D4EB2Du;
            uint y = (uint)cellY * 0x165667B1u;
            return HashU32(x ^ ((y << 13) | (y >> 19)) ^ 0x9E3779B9u);
        }
    }

    public static uint HashU32(uint x)
    {
        unchecked
        {
            x ^= x >> 16;
            x *= 0x7FEB352Du;
            x ^= x >> 15;
            x *= 0x846CA68Bu;
            x ^= x >> 16;
            return x;
        }
    }

    public static float HashToUnitFloat(uint h) => (h & 0x00FF_FFFFu) * (1.0f / 16_777_216.0f);

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0f : 0.0f;
        }

        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    private static float LerpAngle(float a, float b, float t)
    {
        float diff = (b - a) % TwoPi;
        if (diff > MathF.PI)
        {
            diff -= TwoPi;
        }
        else if (diff < -MathF.PI)
        {
            diff += TwoPi;
        }

        return a + diff * t;
    }

    private static float Fract(float x) => x - MathF.Floor(x);

    private static float WrapTimeSec(double timeSec)
    {
        double wrapped = timeSec % 10_000.0;
        if (wrapped < 0.0)
        {
            wrapped += 10_000.0;
        }

        return (float)wrapped;
    }
}
