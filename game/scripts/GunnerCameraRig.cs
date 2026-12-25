using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Mutable zero-allocation smoothing, free-look, and shake-gated recoil state for
/// <see cref="GunnerCameraRig"/> (owned by the active camera controller).
/// </summary>
public struct GunnerCameraRigState
{
    public float AdsBlend;
    public float CurrentFovDeg;
    public float FreeLookYawRad;
    public float FreeLookPitchRad;
    public float RecoilKickBackM;
    public float RecoilPitchRad;
    public int LastMountIndex;
    public int LastFiredCount;
    public bool Initialized;

    public void Reset(float initialFovDeg = GunnerCameraRig.HeroTrackFovDeg)
    {
        AdsBlend = 0.0f;
        CurrentFovDeg = initialFovDeg;
        FreeLookYawRad = 0.0f;
        FreeLookPitchRad = 0.0f;
        RecoilKickBackM = 0.0f;
        RecoilPitchRad = 0.0f;
        LastMountIndex = -1;
        LastFiredCount = 0;
        Initialized = false;
    }
}

/// <summary>Per-frame read-only inputs for <see cref="GunnerCameraRig.TryComputeRigPose"/>.</summary>
public readonly record struct GunnerCameraRigInput(
    int MountIndex,
    bool AdsRequested,
    bool FreeLookHeld,
    float FreeLookDeltaYawRad,
    float FreeLookDeltaPitchRad,
    bool CameraShakeEnabled,
    HeadTrackingPose HeadPose,
    double DeltaSeconds,
    float TrackFovDeg = GunnerCameraRig.HeroTrackFovDeg,
    float AdsFovDeg = GunnerCameraRig.HeroAdsFovDeg);

/// <summary>Zero-allocation computed first-person camera pose and rigid-view seat offset.</summary>
public readonly record struct GunnerCameraRigPose(
    Vector3 CameraPosWorld,
    Basis CameraBasisWorld,
    Vector3 SeatOffsetWorld,
    Vector3 BoreWorldPoint,
    float FovDeg,
    float AdsBlend,
    bool IsHeroStation);

/// <summary>
/// Computes Spec 0095 two-mode first-person gunner and observer camera poses in aircraft space
/// (zero heap allocations). Prefers hero 3D <c>EyeTrack_&lt;id&gt;</c> / <c>EyeAds_&lt;id&gt;</c>
/// datums inside <c>&lt;id&gt;_stations.glb</c> with a gimbal-safe mount-frame basis (safe at
/// <c>-90°</c> straight-down Sperry ball turrets), decoupled MMB/OpenTrack free-look, and
/// shake-gated recoil; retains legacy exterior hull clearance ONLY when no hero station GLB exists.
/// </summary>
public static class GunnerCameraRig
{
    public const float NormalFovDeg = 68.0f;
    public const float ZoomFovDeg = 34.0f;

    public const float HeroTrackFovDeg = 65.0f;
    public const float HeroAdsFovDeg = 42.0f;
    public const float AdsBlendDurationSec = 0.12f;
    public const float AdsOpenTrackEyeBoxClampM = 0.025f;
    public const float TrackOpenTrackLateralClampM = 0.10f;
    public const float TrackOpenTrackVerticalClampM = 0.08f;
    public const float TrackOpenTrackForeAftClampM = 0.10f;

    private const float MaxFreeLookYawRad = 2.10f;
    private const float MaxFreeLookPitchRad = 1.10f;
    private const float FreeLookRecenterRate = 12.0f;
    private const float RecoilDecayTauSec = 0.055f;

    /// <summary>
    /// Converts body-frame vector (<c>+X</c> fwd, <c>+Y</c> right, <c>+Z</c> down) to
    /// Godot local aircraft frame (<c>+X</c> right, <c>+Y</c> up, <c>-Z</c> fwd).
    /// </summary>
    public static Vector3 BodyToLocal(Vec3 b) =>
        new((float)b.Y, (float)-b.Z, (float)-b.X);

    /// <summary>Converts body-frame azimuth/elevation (degrees) to a unit Godot local direction.</summary>
    public static Vector3 AzElToLocalDir(double azDeg, double elDeg)
    {
        double az = azDeg * DeterministicMath.DegToRad;
        double el = elDeg * DeterministicMath.DegToRad;
        double c = DeterministicMath.Cos(el);
        Vec3 body = new(
            c * DeterministicMath.Cos(az),
            c * DeterministicMath.Sin(az),
            -DeterministicMath.Sin(el));
        return BodyToLocal(body).Normalized();
    }

    /// <summary>
    /// Builds a singularity-free mount-frame basis in Godot local aircraft coordinates by applying
    /// azimuth ring yaw around aircraft up (<c>+Y</c>) followed by pitch around turret-local right
    /// (<c>+X</c>). Continuous and gimbal-safe through <c>±90°</c> (Sperry ball &amp; dorsal turrets).
    /// </summary>
    public static Basis BuildGimbalSafeMountBasis(double azDeg, double elDeg)
    {
        float azRad = (float)(azDeg * DeterministicMath.DegToRad);
        float elRad = (float)(elDeg * DeterministicMath.DegToRad);
        Basis yaw = new(Vector3.Up, -azRad);
        Basis pitch = new(Vector3.Right, elRad);
        return (yaw * pitch).Orthonormalized();
    }

    /// <summary>
    /// Spec 0095 two-mode first-person gunner rig (Tracking View &lt;-&gt; RMB Nestle-to-Sight ADS).
    /// When <paramref name="aircraftVisual"/> supplies hero 3D <c>EyeTrack</c>/<c>EyeAds</c>
    /// transforms, never uses exterior hull clearance and returns <see cref="GunnerCameraRigPose.SeatOffsetWorld"/>
    /// relative to the aircraft origin for zero-jitter <see cref="CockpitRigidView"/> rendering.
    /// </summary>
    public static bool TryComputeRigPose(
        AircraftVisual? aircraftVisual,
        GunnerSystem? gunner,
        Vector3 aircraftPos,
        Basis aircraftBasis,
        in GunnerCameraRigInput input,
        ref GunnerCameraRigState state,
        out GunnerCameraRigPose pose)
    {
        if (gunner is null || input.MountIndex < 0 || input.MountIndex >= gunner.MountCount)
        {
            pose = new GunnerCameraRigPose(
                CameraPosWorld: aircraftPos,
                CameraBasisWorld: aircraftBasis,
                SeatOffsetWorld: Vector3.Zero,
                BoreWorldPoint: aircraftPos + (-aircraftBasis.Z) * 400.0f,
                FovDeg: input.TrackFovDeg,
                AdsBlend: 0.0f,
                IsHeroStation: false);
            return false;
        }

        int idx = input.MountIndex;
        GunMountDefinition def = gunner.MountDefinition(idx);
        float dt = (float)Math.Clamp(input.DeltaSeconds, 0.0, 0.1);
        int firedNow = gunner.MountFiredCount(idx);

        if (!state.Initialized || state.LastMountIndex != idx)
        {
            state.Initialized = true;
            state.LastMountIndex = idx;
            state.LastFiredCount = firedNow;
            state.FreeLookYawRad = 0.0f;
            state.FreeLookPitchRad = 0.0f;
            state.RecoilKickBackM = 0.0f;
            state.RecoilPitchRad = 0.0f;
            state.AdsBlend = input.AdsRequested ? 1.0f : 0.0f;
        }

        bool firedShot = firedNow > state.LastFiredCount;
        state.LastFiredCount = firedNow;

        // Smooth ~0.12 s ADS blend ramp with smoothstep ease-in/ease-out.
        float targetAds = input.AdsRequested ? 1.0f : 0.0f;
        float adsStep = dt > 0.0f ? dt / AdsBlendDurationSec : 1.0f;
        state.AdsBlend = Mathf.MoveToward(state.AdsBlend, targetAds, adsStep);
        float easedAds = state.AdsBlend * state.AdsBlend * (3.0f - 2.0f * state.AdsBlend);
        float trackWeight = 1.0f - easedAds;

        // Decoupled MMB free-look: rotates camera locally without mutating GunnerSystem aim.
        if (input.FreeLookHeld)
        {
            state.FreeLookYawRad = Mathf.Clamp(
                state.FreeLookYawRad + input.FreeLookDeltaYawRad, -MaxFreeLookYawRad, MaxFreeLookYawRad);
            state.FreeLookPitchRad = Mathf.Clamp(
                state.FreeLookPitchRad + input.FreeLookDeltaPitchRad, -MaxFreeLookPitchRad, MaxFreeLookPitchRad);
        }
        else if (dt > 0.0f)
        {
            float decay = MathF.Exp(-FreeLookRecenterRate * dt);
            state.FreeLookYawRad *= decay;
            state.FreeLookPitchRad *= decay;
            if (MathF.Abs(state.FreeLookYawRad) < 1e-4f) state.FreeLookYawRad = 0.0f;
            if (MathF.Abs(state.FreeLookPitchRad) < 1e-4f) state.FreeLookPitchRad = 0.0f;
        }

        // Physical camera recoil impulse STRICTLY gated on cameraShakeEnabled (owner preference).
        if (!input.CameraShakeEnabled)
        {
            state.RecoilKickBackM = 0.0f;
            state.RecoilPitchRad = 0.0f;
        }
        else
        {
            if (dt > 0.0f)
            {
                float rDecay = MathF.Exp(-dt / RecoilDecayTauSec);
                state.RecoilKickBackM *= rDecay;
                state.RecoilPitchRad *= rDecay;
                if (state.RecoilKickBackM < 1e-5f) state.RecoilKickBackM = 0.0f;
                if (state.RecoilPitchRad < 1e-5f) state.RecoilPitchRad = 0.0f;
            }
            if (firedShot)
            {
                float massScale = def.Gun.ProjectileMassKg >= 0.08
                    ? 1.35f
                    : (def.Gun.ProjectileMassKg >= 0.03 ? 1.0f : 0.65f);
                state.RecoilKickBackM = MathF.Min(0.012f, state.RecoilKickBackM + 0.0055f * massScale);
                state.RecoilPitchRad = MathF.Min(0.010f, state.RecoilPitchRad + 0.0038f * massScale);
            }
        }

        Transform3D trackLocal = Transform3D.Identity;
        Transform3D adsLocal = Transform3D.Identity;
        bool hasHero = aircraftVisual is not null
            && aircraftVisual.TryGetStationEyeTransforms(def.Name, out trackLocal, out adsLocal);

        double desiredAzDeg = gunner.MountTargetAzimuthDeg(idx);
        double desiredElDeg = gunner.MountTargetElevationDeg(idx);
        double physAzDeg = gunner.MountAzimuthDeg(idx);
        double physElDeg = gunner.MountElevationDeg(idx);

        // Gimbal-safe mount-frame bases (continuous at -90 deg straight-down ball turret).
        Basis trackMountBasis = BuildGimbalSafeMountBasis(desiredAzDeg, desiredElDeg);
        Basis adsMountBasis = BuildGimbalSafeMountBasis(physAzDeg, physElDeg);

        Vector3 eyeLocal;
        Basis localLook;
        float fovDeg;

        if (hasHero)
        {
            // Hero 3D interior station: NEVER call ComputeExteriorHullClearance.
            // trackLocal / adsLocal already inherit b24j BallTurretLift and turret articulation.
            eyeLocal = trackLocal.Origin.Lerp(adsLocal.Origin, easedAds);
            if (easedAds <= 1e-5f)
            {
                localLook = trackMountBasis;
            }
            else if (easedAds >= 1.0f - 1e-5f)
            {
                localLook = adsMountBasis;
            }
            else
            {
                Quaternion qTrack = trackMountBasis.GetRotationQuaternion();
                Quaternion qAds = adsMountBasis.GetRotationQuaternion();
                localLook = new Basis(qTrack.Slerp(qAds, easedAds)).Orthonormalized();
            }

            float trackFov = input.TrackFovDeg > 10.0f ? input.TrackFovDeg : HeroTrackFovDeg;
            float adsFov = input.AdsFovDeg > 10.0f ? input.AdsFovDeg : HeroAdsFovDeg;
            fovDeg = Mathf.Lerp(trackFov, adsFov, easedAds);
        }
        else
        {
            // Legacy fallback ONLY when no <id>_stations.glb exists for this aircraft/station.
            Vector3 pivotLocal = BodyToLocal(def.PivotBody);
            if (aircraftVisual is not null && !string.IsNullOrEmpty(def.RetractNode))
            {
                pivotLocal.Y += aircraftVisual.GetRetractOffsetY(def.RetractNode);
            }

            localLook = trackMountBasis;
            Vector3 aimLocal = (-localLook.Z).Normalized();
            Vector3 eyeUp = localLook.Y;
            GunnerSystem.GetAzimuthArcBounds(def, out double azCenterDeg, out _, out _);
            eyeLocal = pivotLocal + ComputeExteriorHullClearance(def, azCenterDeg, aimLocal, eyeUp);
            fovDeg = Mathf.Lerp(NormalFovDeg, ZoomFovDeg, easedAds);
        }

        // Apply decoupled MMB Free-Look (attenuated to zero in ADS so sight alignment locks cleanly).
        float effFreeYaw = state.FreeLookYawRad * trackWeight;
        float effFreePitch = state.FreeLookPitchRad * trackWeight;
        if (MathF.Abs(effFreeYaw) > 1e-5f || MathF.Abs(effFreePitch) > 1e-5f)
        {
            localLook = (localLook * new Basis(Vector3.Up, effFreeYaw) * new Basis(Vector3.Right, effFreePitch))
                .Orthonormalized();
        }

        // Apply decoupled OpenTrack 6-DOF head tracking:
        // - Tracking View: natural local yaw/pitch/roll + clamped compartment translation (never slews gun).
        // - ADS View: smoothly clamps yaw/pitch/translation into a subtle +/-2.5 cm eye-box translation
        //   so physical 3D sight alignment and collimated parallax remain rock solid.
        if (input.HeadPose.IsActive)
        {
            float htYaw = (float)input.HeadPose.YawRad * trackWeight;
            float htPitch = (float)input.HeadPose.PitchRad * trackWeight;
            float htRoll = (float)input.HeadPose.RollRad * trackWeight;
            if (MathF.Abs(htYaw) > 1e-5f || MathF.Abs(htPitch) > 1e-5f || MathF.Abs(htRoll) > 1e-5f)
            {
                Basis htRot = new Basis(Vector3.Up, htYaw)
                    * new Basis(Vector3.Right, htPitch)
                    * new Basis(Vector3.Back, htRoll);
                localLook = (localLook * htRot).Orthonormalized();
            }

            float trackX = Mathf.Clamp((float)input.HeadPose.OffsetXM, -TrackOpenTrackLateralClampM, TrackOpenTrackLateralClampM);
            float trackY = Mathf.Clamp((float)input.HeadPose.OffsetYM, -TrackOpenTrackVerticalClampM, TrackOpenTrackVerticalClampM);
            float trackZ = Mathf.Clamp((float)input.HeadPose.OffsetZM, -TrackOpenTrackForeAftClampM, TrackOpenTrackForeAftClampM);

            // In ADS, map raw translation plus gentle head-turn parallax into +/-2.5 cm eye-box.
            float adsX = Mathf.Clamp(
                (float)input.HeadPose.OffsetXM - (float)input.HeadPose.YawRad * 0.045f,
                -AdsOpenTrackEyeBoxClampM, AdsOpenTrackEyeBoxClampM);
            float adsY = Mathf.Clamp(
                (float)input.HeadPose.OffsetYM + (float)input.HeadPose.PitchRad * 0.045f,
                -AdsOpenTrackEyeBoxClampM, AdsOpenTrackEyeBoxClampM);
            float adsZ = Mathf.Clamp(
                (float)input.HeadPose.OffsetZM,
                -AdsOpenTrackEyeBoxClampM, AdsOpenTrackEyeBoxClampM);

            Vector3 htOffsetMount = new(
                Mathf.Lerp(trackX, adsX, easedAds),
                Mathf.Lerp(trackY, adsY, easedAds),
                Mathf.Lerp(trackZ, adsZ, easedAds));
            eyeLocal += adsMountBasis * htOffsetMount;
        }

        // Apply shake-gated recoil impulse (strictly zero when CameraShakeEnabled == false).
        if (input.CameraShakeEnabled && (state.RecoilKickBackM > 0.0f || state.RecoilPitchRad > 0.0f))
        {
            eyeLocal += localLook.Z * state.RecoilKickBackM;
            localLook = (localLook * new Basis(Vector3.Right, state.RecoilPitchRad)).Orthonormalized();
        }

        state.CurrentFovDeg = fovDeg;

        // Keep seatOffsetWorld relative to aircraft origin before adding aircraftPos (CockpitRigidView rule!).
        Vector3 seatOffsetWorld = aircraftBasis * eyeLocal;
        Vector3 camPosWorld = aircraftPos + seatOffsetWorld;
        Basis camBasisWorld = (aircraftBasis * localLook).Orthonormalized();

        Vector3 boreWorldPoint;
        if (aircraftVisual is not null
            && aircraftVisual.TryGetStationMuzzleWorld(def.Name, 0, out Vector3 muzzlePos, out Vector3 muzzleDir))
        {
            boreWorldPoint = muzzlePos + muzzleDir * 600.0f;
        }
        else
        {
            Vector3 pivotLocal = BodyToLocal(def.PivotBody);
            if (aircraftVisual is not null && !string.IsNullOrEmpty(def.RetractNode))
            {
                pivotLocal.Y += aircraftVisual.GetRetractOffsetY(def.RetractNode);
            }
            Vector3 boreLocalDir = BodyToLocal(gunner.MountAimDirBody(idx)).Normalized();
            Vector3 muzzleWorld = aircraftPos + aircraftBasis * pivotLocal;
            boreWorldPoint = muzzleWorld + (aircraftBasis * boreLocalDir) * 600.0f;
        }

        pose = new GunnerCameraRigPose(
            CameraPosWorld: camPosWorld,
            CameraBasisWorld: camBasisWorld,
            SeatOffsetWorld: seatOffsetWorld,
            BoreWorldPoint: boreWorldPoint,
            FovDeg: fovDeg,
            AdsBlend: easedAds,
            IsHeroStation: hasHero);
        return true;
    }

    /// <summary>
    /// Computes a first-person interior camera pose for a non-gun <see cref="CrewStationKind.Observer"/>
    /// station (e.g. Mosquito Navigator, C-47 Co-Pilot / Astrodome, Bf 110 Radar Operator).
    /// Returns <paramref name="seatOffsetWorld"/> relative to aircraft origin for <see cref="CockpitRigidView"/>.
    /// </summary>
    public static bool TryComputeObserverPose(
        AircraftVisual? aircraftVisual,
        CrewStationDefinition? station,
        Vector3 aircraftPos,
        Basis aircraftBasis,
        double lookYawRad,
        double lookPitchRad,
        HeadTrackingPose headPose,
        out Vector3 camPosWorld,
        out Basis camBasisWorld,
        out Vector3 seatOffsetWorld,
        out float fovDeg,
        out bool isHeroStation)
    {
        fovDeg = HeroTrackFovDeg;
        if (station is null)
        {
            camPosWorld = aircraftPos;
            camBasisWorld = aircraftBasis;
            seatOffsetWorld = Vector3.Zero;
            isHeroStation = false;
            return false;
        }

        Vector3 eyeLocal;
        Basis baseLocalBasis = Basis.Identity;
        if (aircraftVisual is not null
            && aircraftVisual.TryGetStationEyeTransforms(station.Id, out Transform3D trackLocal, out _))
        {
            eyeLocal = trackLocal.Origin;
            baseLocalBasis = trackLocal.Basis.Orthonormalized();
            isHeroStation = true;
        }
        else if (station.EyeBody.HasValue)
        {
            eyeLocal = BodyToLocal(station.EyeBody.Value);
            isHeroStation = station.UsesSharedCockpit && (aircraftVisual?.HasActiveHeroCockpit ?? false);
        }
        else
        {
            camPosWorld = aircraftPos;
            camBasisWorld = aircraftBasis;
            seatOffsetWorld = Vector3.Zero;
            isHeroStation = false;
            return false;
        }

        float yaw = headPose.IsActive ? (float)headPose.YawRad : Mathf.Clamp((float)lookYawRad, -2.53f, 2.53f);
        float pitch = headPose.IsActive ? (float)headPose.PitchRad : Mathf.Clamp((float)lookPitchRad, -1.25f, 1.25f);
        float roll = headPose.IsActive ? (float)headPose.RollRad : 0.0f;

        if (headPose.IsActive)
        {
            eyeLocal += baseLocalBasis * new Vector3(
                Mathf.Clamp((float)headPose.OffsetXM, -TrackOpenTrackLateralClampM, TrackOpenTrackLateralClampM),
                Mathf.Clamp((float)headPose.OffsetYM, -TrackOpenTrackVerticalClampM, TrackOpenTrackVerticalClampM),
                Mathf.Clamp((float)headPose.OffsetZM, -TrackOpenTrackForeAftClampM, TrackOpenTrackForeAftClampM));
        }

        // Apply yaw around aircraft-up before trackLocal.Basis so pitched observer datums (e.g.
        // bf110-g4 radar_op pitched down onto the FuG 220b CRT scopes or c47 navigator_astrodome
        // pitched down onto the collar/chart table) start looking directly at the authored target
        // at neutral (0, 0) while keeping the horizon level when panning left or right.
        Basis localLook = new Basis(Vector3.Up, yaw)
            * baseLocalBasis
            * new Basis(Vector3.Right, pitch)
            * new Basis(Vector3.Back, roll);

        seatOffsetWorld = aircraftBasis * eyeLocal;
        camPosWorld = aircraftPos + seatOffsetWorld;
        camBasisWorld = (aircraftBasis * localLook).Orthonormalized();
        return true;
    }

    /// <summary>
    /// Backward-compatible legacy entry point computing a defensive gun mount pose without hero
    /// station bindings (used by callers not yet migrated to <see cref="TryComputeRigPose"/>).
    /// </summary>
    public static bool TryComputeMountPose(
        GunnerSystem? gunner,
        int mountIndex,
        Vector3 aircraftPos,
        Basis aircraftBasis,
        float currentFovDeg,
        out Vector3 camPos,
        out Basis camBasis,
        out Vector3 boreWorldPoint)
    {
        if (gunner is null || mountIndex < 0 || mountIndex >= gunner.MountCount)
        {
            camPos = aircraftPos;
            camBasis = aircraftBasis;
            boreWorldPoint = aircraftPos + (-aircraftBasis.Z) * 400.0f;
            return false;
        }

        GunMountDefinition def = gunner.MountDefinition(mountIndex);
        Vector3 pivotLocal = BodyToLocal(def.PivotBody);
        double aimAzDeg = gunner.MountTargetAzimuthDeg(mountIndex);
        double aimElDeg = gunner.MountTargetElevationDeg(mountIndex);

        Basis localLook = BuildGimbalSafeMountBasis(aimAzDeg, aimElDeg);
        Vector3 aimLocal = (-localLook.Z).Normalized();
        Vector3 eyeUp = localLook.Y;

        GunnerSystem.GetAzimuthArcBounds(def, out double azCenterDeg, out _, out _);
        Vector3 clearanceOffset = ComputeExteriorHullClearance(def, azCenterDeg, aimLocal, eyeUp);
        Vector3 eyeLocal = pivotLocal + clearanceOffset;

        camPos = aircraftPos + aircraftBasis * eyeLocal;
        camBasis = (aircraftBasis * localLook).Orthonormalized();

        Vector3 boreLocalDir = BodyToLocal(gunner.MountAimDirBody(mountIndex)).Normalized();
        Vector3 muzzleWorld = aircraftPos + aircraftBasis * pivotLocal;
        boreWorldPoint = muzzleWorld + (aircraftBasis * boreLocalDir) * 600.0f;
        _ = currentFovDeg;
        return true;
    }

    /// <summary>
    /// Legacy exterior hull clearance used ONLY when an aircraft has no <c>&lt;id&gt;_stations.glb</c>.
    /// Includes the Spec 0095 fix for <c>ju88-a4</c> nose (<c>PivotBody.X &gt; 2.2</c>).
    /// </summary>
    private static Vector3 ComputeExteriorHullClearance(
        GunMountDefinition def, double azCenterDeg, Vector3 aimLocal, Vector3 eyeUp)
    {
        double absCenter = System.Math.Abs(azCenterDeg);

        // Rear tail turrets (B-17G, B-24J, Lancaster, Wellington, Halifax).
        if (def.PivotBody.X < -6.0 && absCenter >= 135.0)
        {
            return Vector3.Back * 1.95f + Vector3.Up * 0.25f + aimLocal * 0.35f;
        }

        // Nose and chin turrets (threshold > 2.2 m covers ju88-a4 nose at X = 2.78 m as well as heavy noses).
        if (def.PivotBody.X > 2.2 && absCenter <= 45.0)
        {
            return Vector3.Forward * 1.55f + eyeUp * 0.15f + aimLocal * 0.30f;
        }

        // Waist / beam / cheek lateral mounts step cleanly outboard past the fuselage skin.
        if (System.Math.Abs(def.PivotBody.Y) >= 0.7)
        {
            float sideSign = def.PivotBody.Y >= 0.0 ? 1.0f : -1.0f;
            return new Vector3(sideSign * 0.58f, 0.22f, 0.0f) + aimLocal * 0.40f;
        }

        // Dorsal / top turrets step cleanly above the turret dome.
        if (def.ElevationMinDeg >= -5.0)
        {
            return Vector3.Up * 0.75f + aimLocal * 0.45f;
        }

        // Ventral / ball turrets step cleanly below the ball dome.
        if (def.ElevationMaxDeg <= 5.0)
        {
            return Vector3.Down * 0.75f + aimLocal * 0.45f;
        }

        // Rear-cockpit / radio flexible guns (e.g. Bf 110 G-4 rear, B-17G radio).
        return Vector3.Up * 0.58f + aimLocal * 0.45f;
    }
}
