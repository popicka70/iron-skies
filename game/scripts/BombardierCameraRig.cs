using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Computes bombardier nose/eyepiece camera poses in aircraft world space and builds a
/// lightweight procedural 3D bombardier nose frame / sight pedestal / switchbox bezel
/// (ADR-0015 procedural geometry, zero GLB downloads).
/// </summary>
public static class BombardierCameraRig
{
    public const string NoseFrameNodeName = "BombardierNoseFrame";
    private const float OpaqueCutoutStepM = 0.22f;

    /// <summary>
    /// Converts body-frame vector (<c>+X</c> fwd, <c>+Y</c> right, <c>+Z</c> down) to
    /// Godot local aircraft frame (<c>+X</c> right, <c>+Y</c> up, <c>-Z</c> fwd), matching
    /// <c>StoreVisual.BodyToLocal</c>.
    /// </summary>
    private static Vector3 BodyToLocal(Vec3 b) =>
        new((float)b.Y, (float)-b.Z, (float)-b.X);

    /// <summary>
    /// Computes the world-space camera pose for the bombardier station or optical eyepiece.
    /// Returns <c>false</c> when <paramref name="spec"/> lacks a station definition.
    /// </summary>
    public static bool TryComputeStationPose(
        BombingSpec? spec,
        Vector3 aircraftPos,
        Basis aircraftBasis,
        double lookYawRad,
        double lookPitchRad,
        bool eyepieceMode,
        out Vector3 camPos,
        out Basis camBasis,
        out float fovDeg)
    {
        if (spec?.Station is not { } station)
        {
            camPos = aircraftPos;
            camBasis = aircraftBasis;
            fovDeg = 60.0f;
            return false;
        }

        Vector3 localEye = BodyToLocal(station.EyeBody);
        Vector3 baseLookLocal = BodyToLocal(station.LookDirBody);
        if (baseLookLocal.LengthSquared() < 1e-6f)
        {
            baseLookLocal = Vector3.Forward;
        }
        else
        {
            baseLookLocal = baseLookLocal.Normalized();
        }

        if (eyepieceMode)
        {
            Vector3 localPos = station.OpticalFlatBody.HasValue
                ? BodyToLocal(station.OpticalFlatBody.Value)
                : localEye;

            Vector3 sightDir = baseLookLocal;
            if (station.OpticalFlatBody.HasValue)
            {
                Vector3 toFlat = BodyToLocal(station.OpticalFlatBody.Value) - localEye;
                if (toFlat.LengthSquared() > 1e-4f)
                {
                    sightDir = toFlat.Normalized();
                }

                // For airframes whose GLB nose/floor lacks a carved cutout (b24j, ju52-3m),
                // step slightly outward along the sight ray so the hull cannot block the view.
                if (!station.HasExteriorCutout)
                {
                    localPos += sightDir * OpaqueCutoutStepM;
                }
            }

            float rawFov = spec.Optics is { FovDeg: > 0.0 } optics
                ? (float)optics.FovDeg
                : (spec.Sight is BombsightKind.NordenM9 or BombsightKind.Lotfe7 or BombsightKind.Lotfe7K
                    ? 20.0f
                    : (float)station.FreeLookFovDeg);
            fovDeg = Mathf.Clamp(rawFov, 14.0f, 68.0f);

            // Permit fine clamped optical panning around the stabilized sight axis.
            float clampedYaw = Mathf.Clamp((float)lookYawRad, -0.45f, 0.45f);
            float clampedPitch = Mathf.Clamp((float)lookPitchRad, -0.45f, 0.45f);
            Basis localSight = BuildLocalLookBasis(sightDir, clampedYaw, clampedPitch);
            camPos = aircraftPos + aircraftBasis * localPos;
            camBasis = (aircraftBasis * localSight).Orthonormalized();
            return true;
        }

        fovDeg = Mathf.Clamp((float)station.FreeLookFovDeg, 35.0f, 80.0f);
        float yaw = Mathf.Clamp((float)lookYawRad, -2.35f, 2.35f);
        float pitch = Mathf.Clamp((float)lookPitchRad, -1.25f, 1.15f);
        Basis localFree = BuildLocalLookBasis(baseLookLocal, yaw, pitch);
        camPos = aircraftPos + aircraftBasis * localEye;
        camBasis = (aircraftBasis * localFree).Orthonormalized();
        return true;
    }

    /// <summary>
    /// Builds a lightweight procedural 3D bombardier nose bezel, sight pedestal, and switchbox
    /// as a hidden child of <paramref name="parent"/>. Skips pilot-aimed/unarmed airframes so
    /// no fictional nose hardware appears in <c>a20g</c>, <c>mosquito-fb6</c>, or fighters.
    /// </summary>
    public static void BuildNoseFrameNode(Node3D parent, BombingSpec spec)
    {
        ArgumentNullException.ThrowIfNull(parent);
        ArgumentNullException.ThrowIfNull(spec);

        Node? existing = parent.GetNodeOrNull(NoseFrameNodeName);
        if (existing is not null)
        {
            parent.RemoveChild(existing);
            existing.QueueFree();
        }

        if (spec.Station is not { } station
            || spec.Sight is BombsightKind.None or BombsightKind.ReflectorDive)
        {
            return;
        }

        var root = new Node3D
        {
            Name = NoseFrameNodeName,
            Visible = false,
        };
        parent.AddChild(root);

        Vector3 eyeLocal = BodyToLocal(station.EyeBody);
        Vector3 flatLocal = station.OpticalFlatBody.HasValue
            ? BodyToLocal(station.OpticalFlatBody.Value)
            : eyeLocal + BodyToLocal(station.LookDirBody).Normalized() * 0.60f;
        Vector3 midSight = eyeLocal.Lerp(flatLocal, 0.58f);

        var matteBlack = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.08f, 0.085f, 0.085f),
            Roughness = 0.72f,
            Metallic = 0.35f,
        };
        var bezelOlive = new StandardMaterial3D
        {
            AlbedoColor = spec.Sight is BombsightKind.Lotfe7 or BombsightKind.Lotfe7K or BombsightKind.GoerzGv219
                ? new Color(0.24f, 0.25f, 0.23f)
                : new Color(0.18f, 0.22f, 0.16f),
            Roughness = 0.68f,
            Metallic = 0.25f,
        };
        var brassMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.58f, 0.48f, 0.26f),
            Roughness = 0.42f,
            Metallic = 0.78f,
        };
        var glassRingMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.68f, 0.78f, 0.74f, 0.08f),
            Roughness = 0.08f,
            Metallic = 0.10f,
            Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
        };

        switch (spec.Sight)
        {
            case BombsightKind.NordenM9:
                BuildNordenPedestal(root, midSight, flatLocal, matteBlack, bezelOlive, brassMat, glassRingMat);
                break;
            case BombsightKind.RafMk14:
            case BombsightKind.RafSabs:
                BuildRafComputorFrame(root, eyeLocal, midSight, flatLocal, matteBlack, bezelOlive, brassMat, glassRingMat);
                break;
            case BombsightKind.Lotfe7:
                BuildLotfeColumn(root, midSight, flatLocal, matteBlack, bezelOlive, brassMat, glassRingMat, compactPeriscope: false);
                break;
            case BombsightKind.Lotfe7K:
                BuildLotfeColumn(root, midSight, flatLocal, matteBlack, bezelOlive, brassMat, glassRingMat, compactPeriscope: true);
                break;
            case BombsightKind.GoerzGv219:
                BuildGoerzHatchFrame(root, midSight, flatLocal, matteBlack, brassMat, glassRingMat);
                break;
        }
    }

    private static void BuildNordenPedestal(
        Node3D root, Vector3 sightPos, Vector3 flatPos,
        Material black, Material olive, Material brass, Material glass)
    {
        AddCylinder(root, "NordenBase", sightPos + new Vector3(0.0f, -0.24f, 0.0f), 0.11f, 0.13f, 0.22f, black);
        AddCylinder(root, "NordenHead", sightPos + new Vector3(0.0f, -0.06f, 0.0f), 0.085f, 0.085f, 0.18f, black);
        AddCylinder(root, "NordenEyepiece", sightPos + new Vector3(0.0f, 0.06f, 0.07f), 0.032f, 0.042f, 0.08f, black);
        AddBox(root, "NordenDrum", sightPos + new Vector3(0.11f, -0.04f, 0.0f), new Vector3(0.05f, 0.09f, 0.09f), brass);
        AddBox(root, "SwitchboxB3A", sightPos + new Vector3(0.30f, -0.05f, 0.14f), new Vector3(0.16f, 0.18f, 0.12f), olive);
        AddOpticalBezel(root, "OpticalFlatRing", flatPos, (flatPos - sightPos).Normalized(), 0.20f, black, glass);
    }

    private static void BuildRafComputorFrame(
        Node3D root, Vector3 eyePos, Vector3 sightPos, Vector3 flatPos,
        Material black, Material olive, Material brass, Material glass)
    {
        AddBox(root, "Mk14Head", sightPos + new Vector3(0.0f, -0.08f, 0.0f), new Vector3(0.18f, 0.14f, 0.16f), black);
        AddBox(root, "Mk14Computor", eyePos + new Vector3(-0.36f, -0.08f, -0.18f), new Vector3(0.18f, 0.22f, 0.30f), olive);
        AddBox(root, "Switchbox5D656", eyePos + new Vector3(0.36f, -0.06f, -0.18f), new Vector3(0.14f, 0.20f, 0.24f), black);
        AddCylinder(root, "WindDial", eyePos + new Vector3(-0.27f, -0.02f, -0.16f), 0.032f, 0.032f, 0.03f, brass);
        AddOpticalBezel(root, "PerspexFlatBezel", flatPos, (flatPos - sightPos).Normalized(), 0.24f, black, glass);
    }

    private static void BuildLotfeColumn(
        Node3D root, Vector3 sightPos, Vector3 flatPos,
        Material black, Material grey, Material brass, Material glass, bool compactPeriscope)
    {
        float rad = compactPeriscope ? 0.055f : 0.072f;
        float h = compactPeriscope ? 0.28f : 0.34f;
        AddCylinder(root, "LotfeBarrel", sightPos + new Vector3(0.0f, -0.08f, 0.0f), rad, rad * 1.1f, h, black);
        AddCylinder(root, "LotfeDrumL", sightPos + new Vector3(-rad - 0.025f, -0.02f, 0.0f), 0.032f, 0.032f, 0.045f, brass);
        AddCylinder(root, "LotfeDrumR", sightPos + new Vector3(rad + 0.025f, -0.02f, 0.0f), 0.032f, 0.032f, 0.045f, brass);
        AddCylinder(root, "LotfeBrowCup", sightPos + new Vector3(0.0f, h * 0.32f, 0.04f), 0.042f, 0.034f, 0.07f, black);
        if (!compactPeriscope)
        {
            AddBox(root, "Zsk244Box", sightPos + new Vector3(0.28f, -0.04f, 0.12f), new Vector3(0.14f, 0.16f, 0.11f), grey);
            AddOpticalBezel(root, "BugkanzelFlat", flatPos, (flatPos - sightPos).Normalized(), 0.20f, grey, glass);
        }
    }

    private static void BuildGoerzHatchFrame(
        Node3D root, Vector3 sightPos, Vector3 flatPos, Material black, Material brass, Material glass)
    {
        AddBox(root, "Gv219RailL", sightPos + new Vector3(-0.14f, -0.08f, 0.0f), new Vector3(0.02f, 0.18f, 0.02f), black);
        AddBox(root, "Gv219RailR", sightPos + new Vector3(0.14f, -0.08f, 0.0f), new Vector3(0.02f, 0.18f, 0.02f), black);
        AddBox(root, "Gv219LevelBar", sightPos + new Vector3(0.0f, 0.01f, 0.0f), new Vector3(0.30f, 0.028f, 0.028f), brass);
        AddOpticalBezel(root, "BodenlukeRing", flatPos, Vector3.Down, 0.26f, black, glass);
    }

    private static void AddOpticalBezel(
        Node3D root, string name, Vector3 pos, Vector3 normal, float radius, Material frameMat, Material lensMat)
    {
        Vector3 n = normal.LengthSquared() > 1e-6f ? normal.Normalized() : Vector3.Down;
        var torus = new MeshInstance3D
        {
            Name = name,
            Position = pos,
            MaterialOverride = frameMat,
            Mesh = new TorusMesh
            {
                InnerRadius = radius * 0.88f,
                OuterRadius = radius,
                Rings = 24,
                RingSegments = 12,
            },
        };
        Vector3 up = Mathf.Abs(n.Dot(Vector3.Up)) > 0.96f ? Vector3.Forward : Vector3.Up;
        torus.Basis = (Basis.LookingAt(n, up) * new Basis(Vector3.Right, Mathf.Pi * 0.5f)).Orthonormalized();
        root.AddChild(torus);

        var pane = new MeshInstance3D
        {
            Name = $"{name}Lens",
            Position = pos,
            MaterialOverride = lensMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            Mesh = new CylinderMesh
            {
                TopRadius = radius * 0.88f,
                BottomRadius = radius * 0.88f,
                Height = 0.004f,
                RadialSegments = 20,
            },
            Basis = torus.Basis,
        };
        root.AddChild(pane);
    }

    private static void AddCylinder(
        Node3D root, string name, Vector3 pos, float topR, float botR, float height, Material mat)
    {
        root.AddChild(new MeshInstance3D
        {
            Name = name,
            Position = pos,
            MaterialOverride = mat,
            Mesh = new CylinderMesh
            {
                TopRadius = topR,
                BottomRadius = botR,
                Height = height,
                RadialSegments = 16,
            },
        });
    }

    private static void AddBox(Node3D root, string name, Vector3 pos, Vector3 size, Material mat)
    {
        root.AddChild(new MeshInstance3D
        {
            Name = name,
            Position = pos,
            MaterialOverride = mat,
            Mesh = new BoxMesh { Size = size },
        });
    }

    private static Basis BuildLocalLookBasis(Vector3 forwardLocal, float yawRad, float pitchRad)
    {
        Vector3 fwd = forwardLocal.Normalized();
        Vector3 refUp = Mathf.Abs(fwd.Dot(Vector3.Up)) > 0.96f ? Vector3.Back : Vector3.Up;
        Basis baseBasis = Basis.LookingAt(fwd, refUp);
        Basis yawRot = new(Vector3.Up, yawRad);
        Basis pitchRot = new(Vector3.Right, pitchRad);
        return (yawRot * baseBasis * pitchRot).Orthonormalized();
    }
}
