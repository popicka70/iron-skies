using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Computes first-person defensive machine gunner camera poses and bore screen projections
/// in aircraft world space (zero allocations).
/// </summary>
public static class GunnerCameraRig
{
    public const float NormalFovDeg = 68.0f;
    public const float ZoomFovDeg = 34.0f;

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
    /// Computes the world-space camera pose for a player-manned defensive gun mount.
    /// Aims immediately along the player's desired mouse aim direction while the physical
    /// turret barrels slew smoothly in <see cref="GunnerSystem"/>.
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
        Vector3 aimLocal = AzElToLocalDir(aimAzDeg, aimElDeg);

        // Gimbal-safe up reference even when aiming straight up (+89 deg) or straight down (-89 deg).
        Vector3 refUpLocal = Vector3.Up;
        if (Mathf.Abs(aimLocal.Dot(Vector3.Up)) > 0.96f)
        {
            double azRad = aimAzDeg * DeterministicMath.DegToRad;
            Vector3 horizFwd = BodyToLocal(new Vec3(
                DeterministicMath.Cos(azRad),
                DeterministicMath.Sin(azRad),
                0.0)).Normalized();
            refUpLocal = aimLocal.Y > 0.0f ? -horizFwd : horizFwd;
        }

        Basis localLook = Basis.LookingAt(aimLocal, refUpLocal);
        Vector3 eyeUp = localLook.Y;

        // Compute outward hull clearance so the gunner's eye sits cleanly outside solid
        // exterior turret fairings, tail cones, nose turrets, dorsal domes, and waist skins.
        GunnerSystem.GetAzimuthArcBounds(def, out double azCenterDeg, out _, out _);
        Vector3 clearanceOffset = ComputeExteriorHullClearance(def, azCenterDeg, aimLocal, eyeUp);
        Vector3 eyeLocal = pivotLocal + clearanceOffset;

        camPos = aircraftPos + aircraftBasis * eyeLocal;
        camBasis = (aircraftBasis * localLook).Orthonormalized();

        // Project physical barrel bore 600 m out so the HUD draws the live slewing bore reticle.
        Vector3 boreLocalDir = BodyToLocal(gunner.MountAimDirBody(mountIndex)).Normalized();
        Vector3 muzzleWorld = aircraftPos + aircraftBasis * pivotLocal;
        boreWorldPoint = muzzleWorld + (aircraftBasis * boreLocalDir) * 600.0f;
        _ = currentFovDeg;
        return true;
    }

    private static Vector3 ComputeExteriorHullClearance(
        GunMountDefinition def, double azCenterDeg, Vector3 aimLocal, Vector3 eyeUp)
    {
        double absCenter = System.Math.Abs(azCenterDeg);

        // Rear tail turrets (B-17G, B-24J, Lancaster, Wellington, Halifax) sit inside the
        // solid exterior tail cone 1.5-2.0 m ahead of the extreme tail stinger tip.
        if (def.PivotBody.X < -6.0 && absCenter >= 135.0)
        {
            return Vector3.Back * 1.95f + Vector3.Up * 0.25f + aimLocal * 0.35f;
        }

        // Nose and chin turrets sit behind exterior glazing/chin fairings.
        if (def.PivotBody.X > 3.0 && absCenter <= 45.0)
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
