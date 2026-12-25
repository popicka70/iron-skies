using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Computes bombardier nose/eyepiece camera poses in aircraft world space, binding cleanly to
/// hero 3D <c>EyeTrack_bombardier</c> / <c>EyeAds_bombardier</c> datums inside
/// <c>&lt;id&gt;_stations.glb</c> when available and falling back to a lightweight procedural
/// bombardier sight pedestal only on aircraft without <c>_stations.glb</c> (ADR-0015 / Spec 0095).
/// </summary>
public static class BombardierCameraRig
{
    public const string NoseFrameNodeName = "BombardierNoseFrame";
    private const float OpaqueCutoutStepM = 0.22f;
    private const float BombardierHeadBoxClampM = 0.10f;

    /// <summary>
    /// Converts body-frame vector (<c>+X</c> fwd, <c>+Y</c> right, <c>+Z</c> down) to
    /// Godot local aircraft frame (<c>+X</c> right, <c>+Y</c> up, <c>-Z</c> fwd), matching
    /// <c>StoreVisual.BodyToLocal</c>.
    /// </summary>
    private static Vector3 BodyToLocal(Vec3 b) =>
        new((float)b.Y, (float)-b.Z, (float)-b.X);

    /// <summary>
    /// Spec 0095 hero-aware bombardier station / eyepiece camera solver. When
    /// <paramref name="aircraftVisual"/> provides a hero 3D <c>bombardier</c> station inside
    /// <c>&lt;id&gt;_stations.glb</c>, hides any legacy procedural <see cref="NoseFrameNodeName"/>
    /// fallback and positions the camera cleanly at <c>EyeTrack_bombardier</c> (or
    /// <c>EyeAds_bombardier</c> in eyepiece mode). Returns <paramref name="seatOffsetWorld"/>
    /// relative to the aircraft origin for zero-jitter <see cref="CockpitRigidView"/> rendering.
    /// </summary>
    public static bool TryComputeStationPose(
        AircraftVisual? aircraftVisual,
        BombingSpec? spec,
        Vector3 aircraftPos,
        Basis aircraftBasis,
        double lookYawRad,
        double lookPitchRad,
        bool eyepieceMode,
        HeadTrackingPose headPose,
        out Vector3 camPos,
        out Basis camBasis,
        out Vector3 seatOffsetWorld,
        out float fovDeg,
        out bool isHeroStation,
        float eyepieceFovOffsetDeg = 0.0f)
    {
        Transform3D trackLocal = Transform3D.Identity;
        Transform3D adsLocal = Transform3D.Identity;
        bool hasHero = aircraftVisual is not null
            && aircraftVisual.HasHeroStation("bombardier")
            && aircraftVisual.TryGetStationEyeTransforms("bombardier", out trackLocal, out adsLocal);

        if (hasHero)
        {
            if (aircraftVisual!.GetNodeOrNull<Node3D>(NoseFrameNodeName) is { Visible: true } legacyNose)
            {
                legacyNose.Visible = false;
            }

            isHeroStation = true;
            Vector3 authoredFwd = (-trackLocal.Basis.Z).LengthSquared() > 1e-6f
                ? (-trackLocal.Basis.Z).Normalized()
                : Vector3.Forward;
            Vector3 specLookLocal = spec?.Station is { } st && BodyToLocal(st.LookDirBody).LengthSquared() > 1e-6f
                ? BodyToLocal(st.LookDirBody).Normalized()
                : authoredFwd;
            Vector3 baseLookLocal = trackLocal.Basis.IsEqualApprox(Basis.Identity)
                ? specLookLocal
                : authoredFwd;

            if (eyepieceMode)
            {
                bool hasDistinctAds = !adsLocal.Origin.IsEqualApprox(trackLocal.Origin);
                Vector3 localPos = hasDistinctAds
                    ? adsLocal.Origin
                    : (spec?.Station?.OpticalFlatBody is { } flatBody
                        ? BodyToLocal(flatBody)
                        : trackLocal.Origin);
                Vector3 sightDir = hasDistinctAds && (-adsLocal.Basis.Z).LengthSquared() > 1e-6f
                    ? (-adsLocal.Basis.Z).Normalized()
                    : baseLookLocal;
                if (!hasDistinctAds && spec?.Station?.OpticalFlatBody is { } flatForDir)
                {
                    Vector3 toFlat = BodyToLocal(flatForDir) - trackLocal.Origin;
                    if (toFlat.LengthSquared() > 1e-4f)
                    {
                        sightDir = toFlat.Normalized();
                    }
                }

                float rawFov = spec?.Optics is { FovDeg: > 0.0 } optics
                    ? (float)optics.FovDeg
                    : (spec?.Sight is BombsightKind.NordenM9 or BombsightKind.Lotfe7 or BombsightKind.Lotfe7K
                        ? 20.0f
                        : (float)(spec?.Station?.FreeLookFovDeg ?? 60.0));
                fovDeg = Mathf.Clamp(rawFov + eyepieceFovOffsetDeg, 10.0f, 68.0f);

                float clampedYaw = Mathf.Clamp((float)lookYawRad, -0.45f, 0.45f);
                float clampedPitch = Mathf.Clamp((float)lookPitchRad, -0.45f, 0.45f);
                Basis localSight = BuildLocalLookBasis(sightDir, clampedYaw, clampedPitch);
                seatOffsetWorld = aircraftBasis * localPos;
                camPos = aircraftPos + seatOffsetWorld;
                camBasis = (aircraftBasis * localSight).Orthonormalized();
                return true;
            }

            Vector3 localEye = trackLocal.Origin;
            float freeYaw = headPose.IsActive
                ? Mathf.Clamp((float)headPose.YawRad, -2.35f, 2.35f)
                : Mathf.Clamp((float)lookYawRad, -2.35f, 2.35f);
            float freePitch = headPose.IsActive
                ? Mathf.Clamp((float)headPose.PitchRad, -1.25f, 1.15f)
                : Mathf.Clamp((float)lookPitchRad, -1.25f, 1.15f);
            Basis localFree = BuildLocalLookBasis(baseLookLocal, freeYaw, freePitch);
            if (headPose.IsActive)
            {
                if (headPose.RollRad != 0.0)
                {
                    localFree = (localFree * new Basis(Vector3.Back, (float)headPose.RollRad)).Orthonormalized();
                }

                localEye += new Vector3(
                    Mathf.Clamp((float)headPose.OffsetXM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM),
                    Mathf.Clamp((float)headPose.OffsetYM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM),
                    Mathf.Clamp((float)headPose.OffsetZM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM));
            }

            fovDeg = spec?.Station is { FreeLookFovDeg: > 10.0 } stationDef
                ? Mathf.Clamp((float)stationDef.FreeLookFovDeg, 35.0f, 80.0f)
                : 65.0f;
            seatOffsetWorld = aircraftBasis * localEye;
            camPos = aircraftPos + seatOffsetWorld;
            camBasis = (aircraftBasis * localFree).Orthonormalized();
            return true;
        }

        // Clean non-blocking fallback when <id>_stations.glb is absent.
        isHeroStation = false;
        double effectiveYaw = !eyepieceMode && headPose.IsActive ? headPose.YawRad : lookYawRad;
        double effectivePitch = !eyepieceMode && headPose.IsActive ? headPose.PitchRad : lookPitchRad;
        if (!TryComputeStationPose(
                spec,
                aircraftPos,
                aircraftBasis,
                effectiveYaw,
                effectivePitch,
                eyepieceMode,
                out camPos,
                out camBasis,
                out fovDeg,
                eyepieceFovOffsetDeg))
        {
            seatOffsetWorld = Vector3.Zero;
            return false;
        }

        if (!eyepieceMode && headPose.IsActive)
        {
            Vector3 headOffsetLocal = new(
                Mathf.Clamp((float)headPose.OffsetXM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM),
                Mathf.Clamp((float)headPose.OffsetYM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM),
                Mathf.Clamp((float)headPose.OffsetZM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM));
            camPos += aircraftBasis * headOffsetLocal;
            if (headPose.RollRad != 0.0)
            {
                camBasis = (camBasis * new Basis(Vector3.Back, (float)headPose.RollRad)).Orthonormalized();
            }
        }

        // Recompute seat offset cleanly from spec local position so CockpitRigidView never cancels world km coords.
        seatOffsetWorld = ComputeFallbackSeatOffsetWorld(spec!, aircraftBasis, eyepieceMode, headPose);
        camPos = aircraftPos + seatOffsetWorld;
        return true;
    }

    /// <summary>
    /// Hides the legacy procedural <see cref="NoseFrameNodeName"/> whenever a hero 3D
    /// <c>bombardier</c> station exists in <c>&lt;id&gt;_stations.glb</c>, when not in
    /// bombardier view, or when looking through the optical bombsight eyepiece.
    /// </summary>
    public static void SyncLegacyNoseFrameVisibility(
        AircraftVisual? aircraftVisual,
        bool inBombardierStation,
        bool eyepieceMode)
    {
        if (aircraftVisual?.GetNodeOrNull<Node3D>(NoseFrameNodeName) is not { } noseFrame)
        {
            return;
        }

        bool showFallback = inBombardierStation
            && !eyepieceMode
            && !aircraftVisual.HasHeroStation("bombardier");
        noseFrame.Visible = showFallback;
    }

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
        out float fovDeg,
        float eyepieceFovOffsetDeg = 0.0f)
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
            fovDeg = Mathf.Clamp(rawFov + eyepieceFovOffsetDeg, 10.0f, 68.0f);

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
            || spec.Sight is BombsightKind.None or BombsightKind.ReflectorDive
            || (parent is AircraftVisual av && av.HasHeroStation("bombardier")))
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
            AlbedoColor = new Color(0.055f, 0.058f, 0.055f),
            AlbedoTexture = GetWrinkleTexture(),
            Roughness = 0.88f,
            Metallic = 0.18f,
            Uv1Scale = new Vector3(4.0f, 4.0f, 4.0f),
        };
        var bezelOlive = new StandardMaterial3D
        {
            AlbedoColor = spec.Sight is BombsightKind.Lotfe7 or BombsightKind.Lotfe7K or BombsightKind.GoerzGv219
                ? new Color(0.16f, 0.17f, 0.155f)
                : new Color(0.12f, 0.145f, 0.105f),
            AlbedoTexture = GetWrinkleTexture(),
            Roughness = 0.82f,
            Metallic = 0.16f,
            Uv1Scale = new Vector3(3.0f, 3.0f, 3.0f),
        };
        var brassMat = new StandardMaterial3D
        {
            AlbedoColor = new Color(0.50f, 0.41f, 0.22f),
            Roughness = 0.48f,
            Metallic = 0.72f,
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
                BuildNordenPedestal(root, eyeLocal, flatLocal, matteBlack, bezelOlive, brassMat, glassRingMat);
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

    private static Texture2D? _wrinkleTexture;

    private static Texture2D GetWrinkleTexture()
    {
        if (_wrinkleTexture is not null)
        {
            return _wrinkleTexture;
        }

        // Subtle procedural wrinkle-enamel grain (ADR-0015, zero external assets).
        var img = Image.CreateEmpty(64, 64, false, Image.Format.Rgba8);
        uint seed = 0x51A7C0DEu;
        for (int y = 0; y < 64; y++)
        {
            for (int x = 0; x < 64; x++)
            {
                seed ^= seed << 13;
                seed ^= seed >> 17;
                seed ^= seed << 5;
                float grain = 0.84f + ((seed & 0xFFu) / 255.0f) * 0.24f;
                img.SetPixel(x, y, new Color(grain, grain, grain, 1.0f));
            }
        }

        _wrinkleTexture = ImageTexture.CreateFromImage(img);
        return _wrinkleTexture;
    }

    private static void BuildNordenPedestal(
        Node3D root, Vector3 eyePos, Vector3 flatPos,
        Material black, Material olive, Material brass, Material glass)
    {
        // Keep the entire Norden pedestal tucked below the eye-to-optical-flat sightline
        // and stow the B-2/B-3A switchbox low on the starboard console so center and right
        // nose glazing stay completely clear.
        Vector3 toFlat = flatPos - eyePos;
        Vector3 fwdDir = toFlat.LengthSquared() > 1e-4f ? toFlat.Normalized() : Vector3.Forward;
        Vector3 pedestalAnchor = new(eyePos.X, eyePos.Y - 0.56f, eyePos.Z - 0.42f);
        AddCylinder(root, "NordenBase", pedestalAnchor + new Vector3(0.0f, -0.06f, 0.0f), 0.075f, 0.095f, 0.16f, black);
        AddCylinder(root, "NordenHead", pedestalAnchor + new Vector3(0.0f, 0.07f, -0.02f), 0.062f, 0.068f, 0.12f, black);
        AddCylinder(root, "NordenEyepiece", pedestalAnchor + new Vector3(0.0f, 0.145f, 0.03f), 0.022f, 0.028f, 0.055f, black);
        AddBox(root, "NordenDrum", pedestalAnchor + new Vector3(0.078f, 0.08f, -0.01f), new Vector3(0.036f, 0.062f, 0.062f), brass);
        AddBox(root, "SwitchboxB3A", eyePos + new Vector3(0.42f, -0.46f, -0.34f), new Vector3(0.14f, 0.11f, 0.11f), olive);
        AddOpticalBezel(root, "OpticalFlatRing", flatPos, fwdDir, 0.20f, black, glass);
    }

    private static void BuildRafComputorFrame(
        Node3D root, Vector3 eyePos, Vector3 sightPos, Vector3 flatPos,
        Material black, Material olive, Material brass, Material glass)
    {
        Vector3 tucked = new(sightPos.X, Mathf.Min(sightPos.Y, eyePos.Y - 0.34f), sightPos.Z);
        AddBox(root, "Mk14Head", tucked + new Vector3(0.0f, -0.06f, 0.0f), new Vector3(0.14f, 0.10f, 0.12f), black);
        AddBox(root, "Mk14Computor", eyePos + new Vector3(-0.42f, -0.26f, -0.24f), new Vector3(0.14f, 0.16f, 0.24f), olive);
        AddBox(root, "Switchbox5D656", eyePos + new Vector3(0.42f, -0.26f, -0.24f), new Vector3(0.12f, 0.15f, 0.20f), black);
        AddCylinder(root, "WindDial", eyePos + new Vector3(-0.34f, -0.21f, -0.20f), 0.026f, 0.026f, 0.024f, brass);
        AddOpticalBezel(root, "PerspexFlatBezel", flatPos, (flatPos - eyePos).Normalized(), 0.24f, black, glass);
    }

    private static void BuildLotfeColumn(
        Node3D root, Vector3 sightPos, Vector3 flatPos,
        Material black, Material grey, Material brass, Material glass, bool compactPeriscope)
    {
        float rad = compactPeriscope ? 0.048f : 0.060f;
        float h = compactPeriscope ? 0.22f : 0.26f;
        Vector3 tucked = sightPos + new Vector3(0.0f, -0.22f, 0.0f);
        AddCylinder(root, "LotfeBarrel", tucked, rad, rad * 1.1f, h, black);
        AddCylinder(root, "LotfeDrumL", tucked + new Vector3(-rad - 0.022f, 0.04f, 0.0f), 0.026f, 0.026f, 0.036f, brass);
        AddCylinder(root, "LotfeDrumR", tucked + new Vector3(rad + 0.022f, 0.04f, 0.0f), 0.026f, 0.026f, 0.036f, brass);
        AddCylinder(root, "LotfeBrowCup", tucked + new Vector3(0.0f, h * 0.45f, 0.03f), 0.034f, 0.028f, 0.055f, black);
        if (!compactPeriscope)
        {
            AddBox(root, "Zsk244Box", tucked + new Vector3(0.32f, -0.06f, 0.14f), new Vector3(0.12f, 0.12f, 0.10f), grey);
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

    private static Vector3 ComputeFallbackSeatOffsetWorld(
        BombingSpec spec,
        Basis aircraftBasis,
        bool eyepieceMode,
        in HeadTrackingPose headPose)
    {
        BombardierStationSpec station = spec.Station!;
        Vector3 localEye = BodyToLocal(station.EyeBody);
        if (eyepieceMode)
        {
            Vector3 localPos = station.OpticalFlatBody.HasValue
                ? BodyToLocal(station.OpticalFlatBody.Value)
                : localEye;
            if (station.OpticalFlatBody.HasValue && !station.HasExteriorCutout)
            {
                Vector3 toFlat = BodyToLocal(station.OpticalFlatBody.Value) - localEye;
                Vector3 sightDir = toFlat.LengthSquared() > 1e-4f
                    ? toFlat.Normalized()
                    : (BodyToLocal(station.LookDirBody).LengthSquared() > 1e-6f
                        ? BodyToLocal(station.LookDirBody).Normalized()
                        : Vector3.Forward);
                localPos += sightDir * OpaqueCutoutStepM;
            }
            return aircraftBasis * localPos;
        }

        if (headPose.IsActive)
        {
            localEye += new Vector3(
                Mathf.Clamp((float)headPose.OffsetXM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM),
                Mathf.Clamp((float)headPose.OffsetYM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM),
                Mathf.Clamp((float)headPose.OffsetZM, -BombardierHeadBoxClampM, BombardierHeadBoxClampM));
        }
        return aircraftBasis * localEye;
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
