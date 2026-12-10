using System;

namespace IronSkies.Game;

/// <summary>
/// Pure-math, engine-free, allocation-free combat and atmospheric FX anchor &amp; classification
/// helpers shared across all 26 aircraft. Preserves <c>spitfire-mk9</c> exact MH434 anchors
/// and 1944 RAF belting verbatim via <see cref="SpitfireCombatFxModel"/>.
/// </summary>
public static class FleetCombatFxModel
{
    public const double CannonProjectileMassThresholdKg = 0.080;
    public const double HeavyCannonProjectileMassThresholdKg = 0.250;

    /// <summary>
    /// Airframe visual bounding box and measured starboard wingtip in Godot local coordinates
    /// (+X right, +Y up, -Z forward, metres).
    /// </summary>
    public readonly record struct AirframeFxBounds(
        float MinX,
        float MaxX,
        float MinY,
        float MaxY,
        float MinZ,
        float MaxZ,
        float WingtipX,
        float WingtipY,
        float WingtipZ)
    {
        public float HalfSpan => MathF.Max(WingtipX, MathF.Max(MathF.Abs(MinX), MathF.Abs(MaxX)));
        public float LengthM => MathF.Max(1.0f, MaxZ - MinZ);

        public static AirframeFxBounds FromDimensions(double wingSpanM, double meanChordM, double fuselageLengthM)
        {
            float halfSpan = double.IsFinite(wingSpanM) && wingSpanM > 2.0 ? (float)(wingSpanM * 0.5) : 5.615f;
            float chord = double.IsFinite(meanChordM) && meanChordM > 0.5 ? (float)meanChordM : 2.0f;
            float length = double.IsFinite(fuselageLengthM) && fuselageLengthM > 3.0
                ? (float)fuselageLengthM
                : MathF.Max(8.5f, chord * 4.6f);
            float noseZ = -length * 0.44f;
            float tailZ = length * 0.56f;
            return new AirframeFxBounds(
                MinX: -halfSpan,
                MaxX: halfSpan,
                MinY: -1.5f,
                MaxY: 1.8f,
                MinZ: noseZ,
                MaxZ: tailZ,
                WingtipX: halfSpan,
                WingtipY: 0.20f,
                WingtipZ: 0.15f * chord);
        }
    }

    public readonly record struct DamageOriginSet(
        SpitfireCombatFxModel.Vec3F StarboardRadiatorExit,
        SpitfireCombatFxModel.Vec3F PortRadiatorExit,
        SpitfireCombatFxModel.Vec3F EngineCowlSmokeOrigin,
        SpitfireCombatFxModel.Vec3F EngineFirePortOrigin,
        SpitfireCombatFxModel.Vec3F EngineFireStbdOrigin);

    /// <summary>
    /// Classifies a fixed-gun projectile for fleet-wide showcase tracer belting.
    /// <c>spitfire-mk9</c> delegates verbatim to <see cref="SpitfireCombatFxModel.ClassifyTracer"/>;
    /// all other armed aircraft classify cannon (20/30 mm) vs MG (.303/13 mm/.50) from
    /// <paramref name="projectileMassKg"/>.
    /// </summary>
    public static SpitfireCombatFxModel.TracerStyle ClassifyTracer(
        string aircraftId,
        int slotIndex,
        int roundIndex,
        double projectileMassKg)
    {
        if (string.Equals(aircraftId, "spitfire-mk9", StringComparison.Ordinal))
        {
            return SpitfireCombatFxModel.ClassifyTracer(slotIndex, roundIndex);
        }

        int r = roundIndex < 0 ? 0 : roundIndex;
        bool isCannon = double.IsFinite(projectileMassKg) && projectileMassKg >= CannonProjectileMassThresholdKg;
        if (isCannon)
        {
            if (r % SpitfireCombatFxModel.HispanoTracerEveryN != 0)
            {
                return new SpitfireCombatFxModel.TracerStyle(
                    SpitfireCombatFxModel.TracerKind.None, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f);
            }
            bool isHeavy = projectileMassKg >= HeavyCannonProjectileMassThresholdKg;
            return new SpitfireCombatFxModel.TracerStyle(
                SpitfireCombatFxModel.TracerKind.Hispano20mm,
                ThicknessM: isHeavy ? 0.115f : 0.095f,
                TailSeconds: isHeavy ? 0.046f : 0.042f,
                CoreR: 1.00f,
                CoreG: 0.88f,
                CoreB: 0.48f);
        }

        if (r % SpitfireCombatFxModel.BrowningTracerEveryN != 0)
        {
            return new SpitfireCombatFxModel.TracerStyle(
                SpitfireCombatFxModel.TracerKind.None, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f);
        }
        return new SpitfireCombatFxModel.TracerStyle(
            SpitfireCombatFxModel.TracerKind.BrowningMg,
            ThicknessM: 0.068f,
            TailSeconds: 0.032f,
            CoreR: 1.00f,
            CoreG: 0.44f,
            CoreB: 0.14f);
    }

    /// <summary>
    /// Derives an engine's high-altitude contrail emitter origin in Godot local coordinates
    /// (+X right, +Y up, -Z forward) from its real propeller/nacelle node so contrails never
    /// clip through the fuselage (centreline nose engines — including the <c>ju52-3m</c>
    /// nose engine and single-engine fighters — emit cleanly aft of the tailplane, while
    /// wing-mounted piston nacelles and jet pods emit cleanly behind their exhaust/nozzle).
    /// </summary>
    public static SpitfireCombatFxModel.Vec3F ComputeContrailOriginGodot(
        SpitfireCombatFxModel.Vec3F propGodot,
        in AirframeFxBounds bounds,
        bool isJet,
        float meanChordM)
    {
        if (MathF.Abs(propGodot.X) < 0.45f)
        {
            // Centreline tractor engine: place stream aft of tailplane to clear fuselage/cockpit.
            float tailZ = MathF.Max(bounds.MaxZ - 0.35f, propGodot.Z + 5.5f);
            return new SpitfireCombatFxModel.Vec3F(propGodot.X, propGodot.Y + 0.04f, tailZ);
        }

        float chord = float.IsFinite(meanChordM) && meanChordM > 0.5f ? meanChordM : 2.4f;
        float aftOffset = isJet
            ? 3.85f
            : Math.Clamp(chord * 1.45f, 3.60f, 5.20f);
        return new SpitfireCombatFxModel.Vec3F(propGodot.X, propGodot.Y, propGodot.Z + aftOffset);
    }

    /// <summary>
    /// Computes humid low-altitude propeller-tip condensation vapour intensity (0..1) for a
    /// single engine. Always returns strictly 0 on turbojets, inactive/feathered engines, or
    /// dry/high-altitude/high-speed cruise. Normalizes RPM against <paramref name="engineMaxRpm"/>
    /// so lower-RPM heavy bomber and tri-motor props (2,050–2,500 RPM) behave realistically
    /// alongside 3,000 RPM fighters.
    /// </summary>
    public static float ComputePropTipVapourIntensity(
        double altitudeMeters,
        double speedMs,
        double engineRpm,
        double engineMaxRpm,
        bool isJet,
        bool engineInactive,
        double relativeHumidity)
    {
        if (isJet || engineInactive)
        {
            return 0.0f;
        }

        double alt = double.IsFinite(altitudeMeters) ? Math.Max(0.0, altitudeMeters) : 0.0;
        double speed = double.IsFinite(speedMs) ? Math.Max(0.0, speedMs) : 0.0;
        double rpm = double.IsFinite(engineRpm) ? Math.Max(0.0, engineRpm) : 0.0;
        double maxRpm = double.IsFinite(engineMaxRpm) && engineMaxRpm > 500.0 ? engineMaxRpm : 3000.0;
        double rh = double.IsFinite(relativeHumidity) ? Math.Clamp(relativeHumidity, 0.0, 1.0) : 0.0;

        double rpmFrac = rpm / maxRpm;
        if (rh < 0.78 || alt >= 2500.0 || speed >= 95.0 || rpmFrac < 0.72)
        {
            return 0.0f;
        }

        double rhScale = SmoothRamp(rh, 0.78, 0.94);
        double rpmScale = SmoothRamp(rpmFrac, 0.72, 0.95);
        double speedFade = 1.0 - SmoothRamp(speed, 55.0, 95.0);
        double altFade = 1.0 - SmoothRamp(alt, 1500.0, 2500.0);
        return (float)Math.Clamp(rhScale * rpmScale * speedFade * altFade, 0.0, 1.0);
    }

    /// <summary>
    /// Derives an under-wing or ventral cartridge-case ejection chute from a gun's Godot
    /// muzzle position (+X right, +Y up, -Z forward).
    /// </summary>
    public static SpitfireCombatFxModel.Vec3F ComputeEjectionChuteGodot(
        SpitfireCombatFxModel.Vec3F muzzleGodot)
    {
        if (MathF.Abs(muzzleGodot.X) > 0.75f)
        {
            // Wing-mounted gun: under-wing ejection slot aft of barrel muzzle.
            return new SpitfireCombatFxModel.Vec3F(
                muzzleGodot.X,
                muzzleGodot.Y - 0.14f,
                muzzleGodot.Z + 0.95f);
        }

        // Nose/cowl-mounted gun: ventral chute beneath forward fuselage.
        return new SpitfireCombatFxModel.Vec3F(
            muzzleGodot.X * 0.55f,
            muzzleGodot.Y - 0.42f,
            muzzleGodot.Z + 1.10f);
    }

    /// <summary>
    /// Derives battle-damage plume origins (radiator/coolant vapour, engine oil smoke, and
    /// engine bay fire) from real propeller/nacelle nodes and airframe bounds.
    /// </summary>
    public static DamageOriginSet ComputeDamageOriginsGodot(
        ReadOnlySpan<SpitfireCombatFxModel.Vec3F> propGodotPositions,
        in AirframeFxBounds bounds,
        bool isJet)
    {
        if (propGodotPositions.Length == 0)
        {
            float noseZ = bounds.MinZ + MathF.Min(2.0f, bounds.LengthM * 0.20f);
            return new DamageOriginSet(
                StarboardRadiatorExit: new(1.1f, -0.4f, noseZ + 2.4f),
                PortRadiatorExit: new(-1.1f, -0.4f, noseZ + 2.4f),
                EngineCowlSmokeOrigin: new(0.0f, 0.2f, noseZ + 0.8f),
                EngineFirePortOrigin: new(-0.42f, 0.28f, noseZ + 0.7f),
                EngineFireStbdOrigin: new(0.42f, 0.28f, noseZ + 0.7f));
        }

        if (propGodotPositions.Length == 1)
        {
            var p = propGodotPositions[0];
            float cowlZ = p.Z + 1.15f;
            float radX = Math.Clamp(bounds.HalfSpan * 0.20f, 0.95f, 1.50f);
            return new DamageOriginSet(
                StarboardRadiatorExit: new(radX, p.Y - 0.52f, cowlZ + 2.15f),
                PortRadiatorExit: new(-radX, p.Y - 0.52f, cowlZ + 2.15f),
                EngineCowlSmokeOrigin: new(p.X, p.Y + 0.05f, cowlZ),
                EngineFirePortOrigin: new(p.X - 0.42f, p.Y + 0.12f, cowlZ - 0.05f),
                EngineFireStbdOrigin: new(p.X + 0.42f, p.Y + 0.12f, cowlZ - 0.05f));
        }

        // Multi-engine (2, 3, or 4 engines): anchor fire/oil/vapour on real port & starboard
        // inner nacelles (or nose + port/starboard wing nacelles on ju52-3m).
        var portEng = propGodotPositions[0];
        var stbdEng = propGodotPositions[propGodotPositions.Length - 1];
        for (int i = 0; i < propGodotPositions.Length; i++)
        {
            var p = propGodotPositions[i];
            if (p.X < -0.5f && (portEng.X >= -0.5f || MathF.Abs(p.X) < MathF.Abs(portEng.X)))
            {
                portEng = p;
            }
            if (p.X > 0.5f && (stbdEng.X <= 0.5f || MathF.Abs(p.X) < MathF.Abs(stbdEng.X)))
            {
                stbdEng = p;
            }
        }

        float nacelleAft = isJet ? 2.10f : 1.35f;
        float radAft = isJet ? 2.80f : 2.35f;
        return new DamageOriginSet(
            StarboardRadiatorExit: new(stbdEng.X, stbdEng.Y - 0.28f, stbdEng.Z + radAft),
            PortRadiatorExit: new(portEng.X, portEng.Y - 0.28f, portEng.Z + radAft),
            EngineCowlSmokeOrigin: new(portEng.X, portEng.Y + 0.08f, portEng.Z + nacelleAft),
            EngineFirePortOrigin: new(portEng.X, portEng.Y + 0.10f, portEng.Z + nacelleAft),
            EngineFireStbdOrigin: new(stbdEng.X, stbdEng.Y + 0.10f, stbdEng.Z + nacelleAft));
    }

    /// <summary>
    /// Projects a ballistic impact recorded in target body coordinates (+X fwd, +Y right, +Z down)
    /// onto an arbitrary airframe's bounding fuselage or wing surface in Godot local coordinates
    /// (+X right, +Y up, -Z forward).
    /// </summary>
    public static SpitfireCombatFxModel.SurfaceHitDecal ProjectHitPointToBounds(
        double bodyX,
        double bodyY,
        double bodyZ,
        in AirframeFxBounds bounds)
    {
        float gx = float.IsFinite((float)bodyY) ? (float)bodyY : 0.0f;
        float gy = float.IsFinite((float)-bodyZ) ? (float)-bodyZ : 0.25f;
        float gz = float.IsFinite((float)-bodyX) ? (float)-bodyX : 0.0f;

        float halfSpan = MathF.Max(3.5f, bounds.HalfSpan);
        float fuseHalfW = Math.Clamp(halfSpan * 0.075f, 0.38f, 1.25f);
        float wingChordHalf = Math.Clamp(bounds.LengthM * 0.13f, 0.90f, 2.35f);
        float wingZMin = bounds.WingtipZ - wingChordHalf * 1.25f;
        float wingZMax = bounds.WingtipZ + wingChordHalf * 1.05f;
        float decalSize = Math.Clamp(halfSpan * 0.016f, 0.16f, 0.26f);

        if (MathF.Abs(gx) > fuseHalfW * 1.30f && gz >= wingZMin && gz <= wingZMax)
        {
            float absX = Math.Clamp(MathF.Abs(gx), fuseHalfW * 1.35f, halfSpan * 0.92f);
            float signX = gx >= 0.0f ? 1.0f : -1.0f;
            float spanFrac = Math.Clamp(absX / halfSpan, 0.0f, 0.95f);
            float clampedZ = Math.Clamp(gz, bounds.WingtipZ - wingChordHalf * (1.0f - 0.35f * spanFrac),
                bounds.WingtipZ + wingChordHalf * (0.75f - 0.25f * spanFrac));
            float midY = bounds.WingtipY;
            float halfThick = Math.Clamp(0.22f * (1.0f - 0.55f * spanFrac), 0.055f, 0.26f);
            bool top = gy >= midY;
            float surfY = top ? midY + halfThick : midY - halfThick;
            var nrm = top
                ? new SpitfireCombatFxModel.Vec3F(0.0f, 1.0f, 0.0f)
                : new SpitfireCombatFxModel.Vec3F(0.0f, -1.0f, 0.0f);
            return new SpitfireCombatFxModel.SurfaceHitDecal(
                new SpitfireCombatFxModel.Vec3F(signX * absX, surfY, clampedZ), nrm, decalSize);
        }

        // Fuselage projection across real nose-to-tail extent.
        float fz = Math.Clamp(gz, bounds.MinZ + 0.45f, bounds.MaxZ - 0.65f);
        float zNorm = (fz - bounds.MinZ) / MathF.Max(1.0f, bounds.LengthM);
        float taper = zNorm < 0.20f
            ? 0.65f + 0.35f * (zNorm / 0.20f)
            : zNorm > 0.65f
                ? MathF.Max(0.32f, 1.0f - 0.68f * ((zNorm - 0.65f) / 0.35f))
                : 1.0f;
        float halfW = fuseHalfW * taper;
        float centerY = 0.5f * (bounds.MinY + bounds.MaxY) * 0.35f + bounds.WingtipY * 0.35f;
        float halfH = Math.Clamp((bounds.MaxY - bounds.MinY) * 0.22f * taper, 0.35f, 1.35f);
        float sideSign = gx >= 0.0f ? 1.0f : -1.0f;
        float fy = Math.Clamp(gy, centerY - halfH * 0.65f, centerY + halfH * 0.65f);
        float dyNorm = (fy - centerY) / MathF.Max(0.15f, halfH);
        float ellipseX = halfW * MathF.Sqrt(MathF.Max(0.15f, 1.0f - 0.55f * dyNorm * dyNorm));
        var nrmFuse = Normalize(new SpitfireCombatFxModel.Vec3F(sideSign, dyNorm * 0.30f, 0.0f));
        return new SpitfireCombatFxModel.SurfaceHitDecal(
            new SpitfireCombatFxModel.Vec3F(sideSign * ellipseX, fy, fz), nrmFuse, decalSize);
    }

    private static SpitfireCombatFxModel.Vec3F Normalize(SpitfireCombatFxModel.Vec3F v)
    {
        float len = MathF.Sqrt(v.X * v.X + v.Y * v.Y + v.Z * v.Z);
        return len > 1e-5f
            ? new SpitfireCombatFxModel.Vec3F(v.X / len, v.Y / len, v.Z / len)
            : new SpitfireCombatFxModel.Vec3F(0.0f, 1.0f, 0.0f);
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
}
