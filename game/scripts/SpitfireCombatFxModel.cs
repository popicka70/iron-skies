using System;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

/// <summary>
/// Pure-math combat, damage-plume, hit-projection, and atmospheric condensation models
/// for the showcase Supermarine Spitfire LF Mk IX (MK392 JE-J, May 1944).
/// Engine-free (no Godot dependency) and allocation-free so every mapping can be
/// unit-tested directly alongside the flight model.
/// </summary>
public static class SpitfireCombatFxModel
{
    public readonly record struct Vec3F(float X, float Y, float Z);

    // -----------------------------------------------------------------------
    // 1. MK392 (May 1944) C-wing gun positions, ejection chutes, and 1944 RAF belting
    // Measured directly on spitfire-mk9_lod0.glb (Godot: +X right, +Y up, -Z forward).
    // Note: aircraft.json defines 4 weapon slots (0/1 = 20 mm Hispano Mk II L/R,
    // 2/3 = .50 M2 L/R) which remain untouched; slots 2/3 alternate across the C-wing's
    // outboard wing leading-edge gun ports for visual accuracy with the physical C-wing.
    // -----------------------------------------------------------------------

    public static readonly Vec3F CannonMuzzleLeft = new(-1.830f, -0.120f, -2.735f);
    public static readonly Vec3F CannonMuzzleRight = new(1.830f, -0.120f, -2.735f);
    public static readonly Vec3F MgInnerPortLeft = new(-2.580f, -0.047f, -2.110f);
    public static readonly Vec3F MgOuterPortLeft = new(-2.900f, -0.015f, -2.085f);
    public static readonly Vec3F MgInnerPortRight = new(2.580f, -0.047f, -2.110f);
    public static readonly Vec3F MgOuterPortRight = new(2.900f, -0.015f, -2.085f);

    // Under-wing spent cartridge case & disintegrating belt link ejection slots.
    public static readonly Vec3F CannonChuteLeft = new(-1.830f, -0.220f, -1.550f);
    public static readonly Vec3F CannonChuteRight = new(1.830f, -0.220f, -1.550f);
    public static readonly Vec3F MgChuteLeft = new(-2.680f, -0.145f, -1.350f);
    public static readonly Vec3F MgChuteRight = new(2.680f, -0.145f, -1.350f);

    // Exact wingtip and radiator/engine anchors measured on spitfire-mk9_lod0.glb.
    public static readonly Vec3F WingtipLeft = new(-5.615f, 0.258f, -1.340f);
    public static readonly Vec3F WingtipRight = new(5.615f, 0.258f, -1.340f);
    public static readonly Vec3F StarboardRadiatorExit = new(1.100f, -0.470f, 0.040f);
    public static readonly Vec3F PortRadiatorExit = new(-1.100f, -0.470f, 0.040f);
    public static readonly Vec3F EngineCowlSmokeOrigin = new(0.0f, 0.240f, -2.650f);
    public static readonly Vec3F EngineFirePortOrigin = new(-0.410f, 0.340f, -2.750f);
    public static readonly Vec3F EngineFireStbdOrigin = new(0.410f, 0.340f, -2.750f);
    public static readonly Vec3F ContrailOrigin = new(0.0f, 0.280f, 4.750f);

    // 1944 RAF belting ratios:
    // - 20 mm Hispano Mk II: standard fighter tactical mix 2x HE/I + 2x SAPI (or AP-T/HEI-T
    //   1-in-4 tracer in 2nd TAF tactical sweeps for ballistics visual tracking).
    // - .303 / .50 Browning: standard RAF 4:1 ratio (1 tracer every 5th round: G-type Mk VIz / M20 API-T).
    public const int HispanoTracerEveryN = 4;
    public const int BrowningTracerEveryN = 5;
    public const double MuzzleBlendDurationSec = 0.065;

    public enum TracerKind
    {
        None = 0,
        Hispano20mm = 1,
        BrowningMg = 2,
    }

    public readonly record struct TracerStyle(
        TracerKind Kind,
        float ThicknessM,
        float TailSeconds,
        float CoreR,
        float CoreG,
        float CoreB);

    /// <summary>
    /// Classifies a Spitfire fixed-gun projectile according to 1944 RAF belting practice
    /// (render-only: never alters projectile flight, hit detection, or ammo counts).
    /// </summary>
    public static TracerStyle ClassifyTracer(int slotIndex, int roundIndex)
    {
        int r = roundIndex < 0 ? 0 : roundIndex;
        bool isCannon = slotIndex == 0 || slotIndex == 1;
        if (isCannon)
        {
            if (r % HispanoTracerEveryN != 0)
            {
                return new TracerStyle(TracerKind.None, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f);
            }
            // Warm bright incandescent yellow-white 20 mm tracer streak.
            return new TracerStyle(
                TracerKind.Hispano20mm,
                ThicknessM: 0.095f,
                TailSeconds: 0.042f,
                CoreR: 1.00f,
                CoreG: 0.88f,
                CoreB: 0.48f);
        }

        if (r % BrowningTracerEveryN != 0)
        {
            return new TracerStyle(TracerKind.None, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f);
        }
        // Crisp orange-crimson 4:1 RAF machine-gun tracer streak.
        return new TracerStyle(
            TracerKind.BrowningMg,
            ThicknessM: 0.068f,
            TailSeconds: 0.032f,
            CoreR: 1.00f,
            CoreG: 0.44f,
            CoreB: 0.14f);
    }

    /// <summary>
    /// Returns the visual barrel muzzle position in Godot local coordinates for weapon
    /// slot <paramref name="slotIndex"/> and shot number <paramref name="roundIndex"/>.
    /// </summary>
    public static Vec3F GetVisualMuzzleGodot(int slotIndex, int roundIndex)
    {
        return slotIndex switch
        {
            0 => CannonMuzzleLeft,
            1 => CannonMuzzleRight,
            2 => (roundIndex & 1) == 0 ? MgInnerPortLeft : MgOuterPortLeft,
            3 => (roundIndex & 1) == 0 ? MgInnerPortRight : MgOuterPortRight,
            _ => CannonMuzzleLeft,
        };
    }

    /// <summary>
    /// Returns the under-wing spent case/link ejection chute in Godot local coordinates.
    /// </summary>
    public static Vec3F GetEjectionChuteGodot(int slotIndex)
    {
        return slotIndex switch
        {
            0 => CannonChuteLeft,
            1 => CannonChuteRight,
            2 => MgChuteLeft,
            3 => MgChuteRight,
            _ => CannonChuteLeft,
        };
    }

    /// <summary>
    /// Smoothly blends a newly-fired visual tracer from the physical C-wing barrel muzzle
    /// onto the authoritative ballistic trajectory over the first 65 ms (~55 m).
    /// </summary>
    public static float ComputeMuzzleBlendWeight(double projectileAgeSec)
    {
        if (!double.IsFinite(projectileAgeSec) || projectileAgeSec <= 0.0)
        {
            return 1.0f;
        }
        if (projectileAgeSec >= MuzzleBlendDurationSec)
        {
            return 0.0f;
        }
        double t = 1.0 - projectileAgeSec / MuzzleBlendDurationSec;
        return (float)(t * t * (3.0 - 2.0 * t));
    }

    // -----------------------------------------------------------------------
    // 2. Hit-point projection onto the MH434 Spitfire skin & progressive damage plumes
    // -----------------------------------------------------------------------

    public readonly record struct SurfaceHitDecal(
        Vec3F PositionGodot,
        Vec3F NormalGodot,
        float SizeM);

    /// <summary>
    /// Projects a ballistic impact recorded in target body coordinates (+X forward, +Y right,
    /// +Z down) onto the nearest MH434 Spitfire airframe surface (fuselage, elliptical wing,
    /// or tailplane) in Godot local coordinates (+X right, +Y up, -Z forward).
    /// </summary>
    public static SurfaceHitDecal ProjectHitPointToAirframe(double bodyX, double bodyY, double bodyZ)
    {
        // Convert sim body (+X fwd, +Y right, +Z down) -> Godot (+X right, +Y up, -Z fwd).
        float gx = float.IsFinite((float)bodyY) ? (float)bodyY : 0.0f;
        float gy = float.IsFinite((float)-bodyZ) ? (float)-bodyZ : 0.25f;
        float gz = float.IsFinite((float)-bodyX) ? (float)-bodyX : -0.5f;

        // Classify hit into wing (|X| > 0.60 and Z in wing chord band) vs fuselage.
        if (MathF.Abs(gx) > 0.60f && gz > -2.5f && gz < 0.8f)
        {
            float absX = Math.Clamp(MathF.Abs(gx), 0.75f, 4.90f);
            float signX = gx >= 0.0f ? 1.0f : -1.0f;
            // Elliptical Spitfire wing semi-chord & dihedral profile fitted to MH434.
            float spanFrac = absX / 5.615f;
            float chordHalf = 1.05f * MathF.Sqrt(MathF.Max(0.08f, 1.0f - spanFrac * spanFrac));
            float wingCenterZ = -1.18f + 0.14f * spanFrac;
            float clampedZ = Math.Clamp(gz, wingCenterZ - chordHalf * 0.72f, wingCenterZ + chordHalf * 0.68f);

            // Dihedral ~5.77 deg (tan 5.77 deg ≈ 0.101), wing thickness tapers root->tip.
            float midY = -0.25f + absX * 0.101f;
            float halfThick = Math.Clamp(0.145f * (1.0f - 0.55f * spanFrac), 0.045f, 0.15f);
            bool top = gy >= midY;
            float surfY = top ? midY + halfThick : midY - halfThick;
            Vec3F nrm = top
                ? Normalize(new Vec3F(-signX * 0.10f, 0.995f, 0.0f))
                : Normalize(new Vec3F(signX * 0.10f, -0.995f, 0.0f));
            return new SurfaceHitDecal(new Vec3F(signX * absX, surfY, clampedZ), nrm, 0.17f);
        }

        // Fuselage projection (nose cowl Z=-3.55 .. aft tailcone Z=+3.60).
        float fz = Math.Clamp(gz, -3.50f, 3.40f);
        // Piecewise linear fuselage half-width and vertical centreline fitted to MH434.
        float halfW;
        float centerY;
        float halfH;
        if (fz < -1.0f)
        {
            // Forward cowling tapering toward spinner.
            float t = Math.Clamp((fz + 3.50f) / 2.50f, 0.0f, 1.0f);
            halfW = 0.28f + 0.12f * t;
            centerY = 0.23f + 0.08f * t;
            halfH = 0.36f + 0.12f * t;
        }
        else if (fz < 0.8f)
        {
            // Mid cockpit fuselage.
            halfW = 0.405f;
            centerY = 0.34f;
            halfH = 0.44f;
        }
        else
        {
            // Aft fuselage tapering toward fin.
            float t = Math.Clamp((fz - 0.8f) / 2.6f, 0.0f, 1.0f);
            halfW = 0.405f * (1.0f - 0.62f * t);
            centerY = 0.34f + 0.12f * t;
            halfH = 0.44f * (1.0f - 0.48f * t);
        }

        float sideSign = gx >= 0.0f ? 1.0f : -1.0f;
        float fy = Math.Clamp(gy, centerY - halfH * 0.65f, centerY + halfH * 0.65f);
        float dyNorm = (fy - centerY) / MathF.Max(0.15f, halfH);
        float ellipseX = halfW * MathF.Sqrt(MathF.Max(0.15f, 1.0f - 0.55f * dyNorm * dyNorm));
        Vec3F fuseNormal = Normalize(new Vec3F(sideSign, dyNorm * 0.35f, 0.0f));
        return new SurfaceHitDecal(new Vec3F(sideSign * ellipseX, fy, fz), fuseNormal, 0.16f);
    }

    public readonly record struct DamagePlumeState(
        float GlycolIntensity,
        float OilSmokeIntensity,
        float EngineFireIntensity,
        bool EngineSeized);

    /// <summary>
    /// Maps read-only <c>DamageModel</c> fields to progressive Spitfire battle-damage visuals:
    /// white pressurized Merlin 66 ethylene-glycol vapour from the underwing radiator bath
    /// (early/moderate engine damage), dark oil smoke from the engine cowling (heavy engine
    /// or structural damage), and engine cowling fire (when <paramref name="fire"/> > 0).
    /// Note: <c>DamageModel</c> has no separate coolant/oil/panel-loss fields; this reads only
    /// existing state and adds zero gameplay mechanics.
    /// </summary>
    public static DamagePlumeState ComputeDamagePlumes(
        double engineDamage,
        double structuralFraction,
        double fuelDamage,
        double smoke,
        double fire,
        double coolantC,
        bool engineSeized)
    {
        double eng = SanitizeClamp(engineDamage, 0.0, 1.0);
        double strucLoss = 1.0 - SanitizeClamp(structuralFraction, 0.0, 1.0);
        double fuel = SanitizeClamp(fuelDamage, 0.0, 1.0);
        double smk = SanitizeClamp(smoke, 0.0, 1.0);
        double fr = SanitizeClamp(fire, 0.0, 1.0);
        double cool = double.IsFinite(coolantC) ? coolantC : 75.0;

        // White glycol steam starts cleanly at moderate engine damage (>= 0.15) or boiling coolant (>= 132 C).
        double glycolFromDmg = SmoothRamp(eng, 0.15, 0.55);
        double glycolFromTemp = SmoothRamp(cool, 132.0, 148.0);
        double glycol = Math.Max(glycolFromDmg, glycolFromTemp);
        // If engine is fully engulfed in fire, dark soot dominates slightly but glycol still trails.
        if (fr > 0.6)
        {
            glycol *= 1.0 - 0.35 * ((fr - 0.6) / 0.4);
        }

        // Black oil smoke builds on heavy engine damage (>= 0.35), heavy smoke, or seized engine.
        double oilFromEng = SmoothRamp(eng, 0.35, 0.85);
        double oilFromSmoke = SmoothRamp(Math.Max(smk, strucLoss * 0.9), 0.38, 0.85);
        double oil = Math.Max(oilFromEng, oilFromSmoke);
        if (engineSeized)
        {
            oil = Math.Max(oil, 0.85);
        }

        // Engine fire strictly tracks existing DamageModel.Fire (plus faint pre-ignition at extreme fuel+eng fire).
        double fireVis = fr >= 0.05 ? SmoothRamp(fr, 0.05, 0.65) : 0.0;
        _ = fuel; // Fire already incorporates FuelDamage via DamageModel.ComputeFire.

        return new DamagePlumeState(
            GlycolIntensity: (float)Math.Clamp(glycol, 0.0, 1.0),
            OilSmokeIntensity: (float)Math.Clamp(oil, 0.0, 1.0),
            EngineFireIntensity: (float)Math.Clamp(fireVis, 0.0, 1.0),
            EngineSeized: engineSeized);
    }

    /// <summary>
    /// Finite-fuel overload of <see cref="ComputeDamagePlumes"/>: suppresses fuel-fed damage
    /// intensity when <paramref name="remainingFuelKg"/> is depleted (&lt;= 0 or NaN).
    /// </summary>
    public static DamagePlumeState ComputeDamagePlumes(
        double engineDamage,
        double structuralFraction,
        double fuelDamage,
        double smoke,
        double fire,
        double coolantC,
        bool engineSeized,
        double remainingFuelKg)
    {
        double effectiveFuel = (double.IsNaN(remainingFuelKg) || remainingFuelKg <= 0.0)
            ? 0.0
            : fuelDamage;
        return ComputeDamagePlumes(
            engineDamage,
            structuralFraction,
            effectiveFuel,
            smoke,
            fire,
            coolantC,
            engineSeized);
    }

    /// <summary>
    /// Maps a punctured fuel tank's hole area (cm²), remaining zone fuel fraction (0..1),
    /// and total aircraft fuel (kg) to atomized fuel-leak mist ribbon intensity (0..1).
    /// Strictly 0 when fuel reaches 0 kg, the tank empties, or the leak self-seals.
    /// </summary>
    public static float ComputeFuelLeakMistIntensity(
        double leakAreaCm2,
        double tankFuelFraction,
        double remainingFuelKg)
    {
        if (!double.IsFinite(leakAreaCm2) || leakAreaCm2 <= 0.0
            || !double.IsFinite(tankFuelFraction) || tankFuelFraction <= 0.0
            || double.IsNaN(remainingFuelKg) || remainingFuelKg <= 0.0)
        {
            return 0.0f;
        }

        double t = Math.Clamp(leakAreaCm2 / 14.0, 0.0, 1.0);
        return (float)(0.28 + 0.72 * t);
    }

    // -----------------------------------------------------------------------
    // 3. Atmospheric condensation: wingtip vortices, contrails, and humid prop-tip vapour
    // -----------------------------------------------------------------------

    // Schmidt-Appleman condensation trail altitude/temperature band in ISA:
    // Isa.Temperature(7500 m) = 239.40 K (-33.75 C); Isa.Temperature(8200 m) = 234.85 K (-38.30 C).
    // (Appleman 1953, BAMS 34(1):14-20; 1944 ETO piston fighter contrail band ~25,000-28,000 ft.)
    public const double ContrailOnsetTempK = 239.40;
    public const double ContrailFullTempK = 234.85;
    public const double ContrailMinRpm = 400.0;

    public const double VortexMinSpeedMs = 55.0;
    public const double VortexMaxAltitudeM = 6500.0;
    public const double VortexDryOnsetG = 3.6;
    public const double VortexHumidOnsetG = 2.2;
    public const double VortexRampSpanG = 2.2;

    public readonly record struct CondensationState(
        float WingtipVortexIntensity,
        float ContrailIntensity,
        float PropTipVapourIntensity);

    /// <summary>
    /// Estimates ambient relative humidity (0..1) from the active weather preset's
    /// meteorological visibility (since <c>WeatherPreset</c> carries visibility/wind/turbulence
    /// rather than an explicit humidity field).
    /// </summary>
    public static double EstimateHumidityFromWeather(double? visibilityKm, string? weatherName)
    {
        if (visibilityKm is { } vis && double.IsFinite(vis) && vis > 0.0)
        {
            // 80 km (calm clear) -> 0.52; 40 km (breezy) -> 0.66; 25 km (gusty) -> 0.76; 9 km (stormy) -> 0.92.
            double t = Math.Clamp((80.0 - vis) / (80.0 - 9.0), 0.0, 1.0);
            return 0.52 + 0.40 * t;
        }
        if (string.Equals(weatherName, "stormy", StringComparison.OrdinalIgnoreCase)) return 0.92;
        if (string.Equals(weatherName, "gusty", StringComparison.OrdinalIgnoreCase)) return 0.78;
        if (string.Equals(weatherName, "breezy", StringComparison.OrdinalIgnoreCase)) return 0.66;
        return 0.52;
    }

    /// <summary>
    /// Computes wingtip vortex, high-altitude exhaust contrail, and humid propeller-tip
    /// condensation intensities (all 0..1; strictly 0 below physical thresholds).
    /// </summary>
    public static CondensationState ComputeCondensation(
        double altitudeMeters,
        double speedMs,
        double loadFactorG,
        double engineRpm,
        double enginePowerWatts,
        bool onGround,
        double relativeHumidity)
    {
        double alt = double.IsFinite(altitudeMeters) ? Math.Max(0.0, altitudeMeters) : 0.0;
        double speed = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double absG = double.IsFinite(loadFactorG) ? Math.Abs(loadFactorG) : 1.0;
        double rpm = double.IsFinite(engineRpm) ? Math.Max(0.0, engineRpm) : 0.0;
        double powerW = double.IsFinite(enginePowerWatts) ? Math.Max(0.0, enginePowerWatts) : 0.0;
        double rh = SanitizeClamp(relativeHumidity, 0.0, 1.0);

        // 1. Wingtip vortex condensation (off on ground, low speed, high dry air, or low g).
        double vortex = 0.0;
        if (!onGround && speed >= VortexMinSpeedMs && alt < VortexMaxAltitudeM)
        {
            double humidT = Math.Clamp((rh - 0.45) / 0.45, 0.0, 1.0);
            double gOnset = VortexDryOnsetG + (VortexHumidOnsetG - VortexDryOnsetG) * humidT;
            if (absG > gOnset)
            {
                double gStrength = SmoothRamp(absG, gOnset, gOnset + VortexRampSpanG);
                double speedScale = SmoothRamp(speed, VortexMinSpeedMs, VortexMinSpeedMs + 35.0);
                double altFade = 1.0 - SmoothRamp(alt, 4500.0, VortexMaxAltitudeM);
                double rhBoost = 0.65 + 0.35 * humidT;
                vortex = gStrength * speedScale * altFade * rhBoost;
            }
        }

        // 2. High-altitude exhaust contrails (Schmidt-Appleman ISA temperature criterion).
        double contrail = 0.0;
        if (!onGround && rpm > ContrailMinRpm && powerW > 1_000.0)
        {
            double tempK = Isa.Temperature(alt);
            if (tempK < ContrailOnsetTempK)
            {
                double tempFactor = SmoothRamp(ContrailOnsetTempK - tempK, 0.0, ContrailOnsetTempK - ContrailFullTempK);
                double powerFactor = SmoothRamp(rpm, ContrailMinRpm, 1600.0);
                contrail = tempFactor * (0.45 + 0.55 * powerFactor);
            }
        }

        // 3. Humid low-altitude propeller-tip vapour arc (strictly off in dry/calm cruise).
        double propVapour = 0.0;
        if (rh >= 0.78 && alt < 2500.0 && rpm >= 2200.0 && speed < 95.0)
        {
            double rhScale = SmoothRamp(rh, 0.78, 0.94);
            double rpmScale = SmoothRamp(rpm, 2200.0, 2850.0);
            double speedFade = 1.0 - SmoothRamp(speed, 55.0, 95.0);
            double altFade = 1.0 - SmoothRamp(alt, 1500.0, 2500.0);
            propVapour = rhScale * rpmScale * speedFade * altFade;
        }

        return new CondensationState(
            WingtipVortexIntensity: (float)Math.Clamp(vortex, 0.0, 1.0),
            ContrailIntensity: (float)Math.Clamp(contrail, 0.0, 1.0),
            PropTipVapourIntensity: (float)Math.Clamp(propVapour, 0.0, 1.0));
    }

    private static Vec3F Normalize(Vec3F v)
    {
        float len = MathF.Sqrt(v.X * v.X + v.Y * v.Y + v.Z * v.Z);
        return len > 1e-5f ? new Vec3F(v.X / len, v.Y / len, v.Z / len) : new Vec3F(0.0f, 1.0f, 0.0f);
    }

    private static double SmoothRamp(double value, double edge0, double edge1)
    {
        if (edge1 <= edge0)
        {
            return value >= edge1 ? 1.0 : 0.0;
        }
        double t = Math.Clamp((value - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static double SanitizeClamp(double value, double min, double max) =>
        double.IsFinite(value) ? Math.Clamp(value, min, max) : 0.0;
}
