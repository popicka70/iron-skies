using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Per-aircraft ground contact shadows and tyre ambient occlusion (all aircraft).
/// Measures exact tyre contact points once at load time from the visual landing-gear
/// meshes (<c>GearMainL</c>, <c>GearMainR</c>, <c>GearTail</c>) and projects lightweight,
/// ground-aligned <see cref="Decal"/> blobs directly onto runways, aprons and terrain
/// whenever the aircraft is parked or taxiing. Hidden with zero GPU cost in flight.
/// </summary>
public sealed partial class WheelContactShadows : Node3D
{
    private const int TextureSize = 64;
    private static ImageTexture? _wheelAlbedo;
    private static ImageTexture? _wheelOrm;
    private static ImageTexture? _bellyAlbedo;
    private static ImageTexture? _bellyOrm;

    private readonly struct WheelSlot
    {
        public readonly Vector3 LocalContact;
        public readonly WheelFootprint Footprint;
        public readonly Decal Decal;

        public WheelSlot(Vector3 localContact, WheelFootprint footprint, Decal decal)
        {
            LocalContact = localContact;
            Footprint = footprint;
            Decal = decal;
        }
    }

    private readonly List<WheelSlot> _wheels = new(3);
    private Decal? _bellyDecal;
    private Vector3 _bellyLocalOffset;
    private float _wingSpanM = 11.0f;
    private float _fuselageLengthM = 9.0f;
    private bool _visibleAny;

    /// <summary>Height of each wheel (left, right, third) above the ground with the oleo extended; negative: pushed in.</summary>
    public readonly float[] RestClearanceM = new float[3];

    public bool HasThreeWheels => _wheels.Count == 3;

    public void Build(
        Node3D owner,
        string aircraftId,
        Node3D? gearMainLeft,
        Node3D? gearMainRight,
        Node3D? gearTail,
        Node3D? fallbackRoot = null)
    {
        EnsureTextures();

        // Measure approximate airframe span/length for soft belly AO sizing.
        Aabb bodyAabb = ComputeSubtreeAabb(owner, owner);
        if (bodyAabb.Size.LengthSquared() > 1e-4f)
        {
            _wingSpanM = Mathf.Clamp(bodyAabb.Size.X, 6.0f, 36.0f);
            _fuselageLengthM = Mathf.Clamp(bodyAabb.Size.Z, 6.0f, 28.0f);
            _bellyLocalOffset = new Vector3(
                bodyAabb.GetCenter().X,
                bodyAabb.Position.Y,
                bodyAabb.GetCenter().Z * 0.55f);
        }

        TryAddWheel(owner, aircraftId, gearMainLeft, isSecondary: false, "WheelShadowL");
        TryAddWheel(owner, aircraftId, gearMainRight, isSecondary: false, "WheelShadowR");
        TryAddWheel(owner, aircraftId, gearTail, isSecondary: true, "WheelShadowTail");

        // Fallback aircraft (SpitfireVisual / BomberVisual without named GLB gear legs).
        if (_wheels.Count == 0 && fallbackRoot is not null)
        {
            float halfTrack = Mathf.Clamp(_wingSpanM * 0.10f, 0.85f, 3.2f);
            float lowestY = bodyAabb.Size.LengthSquared() > 1e-4f ? bodyAabb.Position.Y : -1.50f;
            AddExplicitWheel(new Vector3(-halfTrack, lowestY, -0.85f), 0.26f, 0.62f, false, "WheelShadowL");
            AddExplicitWheel(new Vector3(halfTrack, lowestY, -0.85f), 0.26f, 0.62f, false, "WheelShadowR");
            AddExplicitWheel(new Vector3(0.0f, lowestY + 0.95f, _fuselageLengthM * 0.48f), 0.16f, 0.28f, true, "WheelShadowTail");
        }

        if (_wheels.Count > 0)
        {
            _bellyDecal = CreateDecal("BellyAoShadow", _bellyAlbedo!, _bellyOrm!, normalFade: 0.70f);
            AddChild(_bellyDecal);
        }

        HideAll();
    }

    /// <summary>
    /// The sun's shadow is real since spec 0076; these spots only stand for sky light that the tyres and the
    /// fuselage block, so they are weaker than when they replaced the shadow.
    /// </summary>
    private const float SkyShare = 0.60f;

    /// <summary>Updates decals against a flat ground plane (e.g. Gallery apron).</summary>
    public void UpdateFlatGround(Transform3D aircraftGlobal, double groundElevationY, double gearPosition)
    {
        if (_wheels.Count == 0)
        {
            return;
        }

        if (gearPosition <= WheelContactShadowModel.MinGearForShadow
            || aircraftGlobal.Origin.Y - groundElevationY > 6.0)
        {
            HideAll();
            return;
        }

        Basis groundBasis = HeadingBasis(aircraftGlobal.Basis, Vector3.Up);
        bool anyVisible = false;

        for (int i = 0; i < _wheels.Count; i++)
        {
            WheelSlot slot = _wheels[i];
            Vector3 wheelWorld = aircraftGlobal * slot.LocalContact;
            float clearance = (float)(wheelWorld.Y - groundElevationY);
            ContactShadowSample sample = WheelContactShadowModel.ComputeWheelShadow(
                clearance, (float)gearPosition, slot.Footprint);
            if (!sample.Visible)
            {
                slot.Decal.Visible = false;
                continue;
            }

            slot.Decal.GlobalTransform = new Transform3D(
                groundBasis, new Vector3(wheelWorld.X, (float)groundElevationY, wheelWorld.Z));
            slot.Decal.Size = new Vector3(sample.WidthMeters, slot.Footprint.BoxHeightMeters, sample.LengthMeters);
            slot.Decal.Modulate = new Color(1.0f, 1.0f, 1.0f, sample.Opacity * SkyShare);
            slot.Decal.Visible = true;
            anyVisible = true;
        }

        if (_bellyDecal is not null)
        {
            Vector3 bellyWorld = aircraftGlobal * _bellyLocalOffset;
            float bellyClearance = (float)Math.Max(0.0, aircraftGlobal.Origin.Y - groundElevationY);
            ContactShadowSample belly = WheelContactShadowModel.ComputeBellyAoShadow(
                bellyClearance, (float)gearPosition, _wingSpanM, _fuselageLengthM);
            if (belly.Visible)
            {
                _bellyDecal.GlobalTransform = new Transform3D(
                    groundBasis, new Vector3(bellyWorld.X, (float)groundElevationY, bellyWorld.Z));
                _bellyDecal.Size = new Vector3(belly.WidthMeters, 0.34f, belly.LengthMeters);
                _bellyDecal.Modulate = new Color(1.0f, 1.0f, 1.0f, belly.Opacity * SkyShare);
                _bellyDecal.Visible = true;
                anyVisible = true;
            }
            else
            {
                _bellyDecal.Visible = false;
            }
        }

        _visibleAny = anyVisible;
    }

    /// <summary>
    /// Updates decals against the authoritative <see cref="IGroundSurface"/> (including
    /// sloped Normandy runways and <c>--globe</c> round Earth). Early-outs in O(1) when
    /// airborne or gear is retracted.
    /// </summary>
    public void UpdateTerrainGround(
        Transform3D aircraftGlobal,
        IGroundSurface ground,
        RenderOrigin origin,
        double gearPosition,
        double aircraftAgl)
    {
        if (_wheels.Count == 0)
        {
            return;
        }

        if (gearPosition <= WheelContactShadowModel.MinGearForShadow || aircraftAgl > 6.5)
        {
            HideAll();
            return;
        }

        Vector3 up = Vector3.Up;
        if (origin.Globe is { } globe)
        {
            Vec3 acEnu = SimBridge.ToSim(aircraftGlobal.Origin, origin);
            up = globe.Orientation(acEnu, Basis.Identity).Y.Normalized();
        }

        Basis groundBasis = HeadingBasis(aircraftGlobal.Basis, up);
        bool anyVisible = false;

        for (int i = 0; i < _wheels.Count; i++)
        {
            WheelSlot slot = _wheels[i];
            Vector3 wheelWorld = aircraftGlobal * slot.LocalContact;
            Vec3 wheelEnu = SimBridge.ToSim(wheelWorld, origin);
            double groundH = ground.HeightAt(wheelEnu.X, wheelEnu.Y);
            float clearance = (float)(wheelEnu.Z - groundH);
            if (i < RestClearanceM.Length) RestClearanceM[i] = clearance;
            ContactShadowSample sample = WheelContactShadowModel.ComputeWheelShadow(
                clearance, (float)gearPosition, slot.Footprint);
            if (!sample.Visible)
            {
                slot.Decal.Visible = false;
                continue;
            }

            Vector3 groundPos = SimBridge.ToGodot(new Vec3(wheelEnu.X, wheelEnu.Y, groundH), origin);
            slot.Decal.GlobalTransform = new Transform3D(groundBasis, groundPos);
            slot.Decal.Size = new Vector3(sample.WidthMeters, slot.Footprint.BoxHeightMeters, sample.LengthMeters);
            slot.Decal.Modulate = new Color(1.0f, 1.0f, 1.0f, sample.Opacity * SkyShare);
            slot.Decal.Visible = true;
            anyVisible = true;
        }

        if (_bellyDecal is not null)
        {
            Vector3 bellyWorld = aircraftGlobal * _bellyLocalOffset;
            Vec3 bellyEnu = SimBridge.ToSim(bellyWorld, origin);
            double bellyGroundH = ground.HeightAt(bellyEnu.X, bellyEnu.Y);
            float bellyClearance = (float)Math.Max(0.0, aircraftAgl);
            ContactShadowSample belly = WheelContactShadowModel.ComputeBellyAoShadow(
                bellyClearance, (float)gearPosition, _wingSpanM, _fuselageLengthM);
            if (belly.Visible)
            {
                Vector3 groundPos = SimBridge.ToGodot(new Vec3(bellyEnu.X, bellyEnu.Y, bellyGroundH), origin);
                _bellyDecal.GlobalTransform = new Transform3D(groundBasis, groundPos);
                _bellyDecal.Size = new Vector3(belly.WidthMeters, 0.34f, belly.LengthMeters);
                _bellyDecal.Modulate = new Color(1.0f, 1.0f, 1.0f, belly.Opacity * SkyShare);
                _bellyDecal.Visible = true;
                anyVisible = true;
            }
            else
            {
                _bellyDecal.Visible = false;
            }
        }

        _visibleAny = anyVisible;
    }

    public void HideAll()
    {
        if (!_visibleAny)
        {
            return;
        }

        for (int i = 0; i < _wheels.Count; i++)
        {
            _wheels[i].Decal.Visible = false;
        }

        if (_bellyDecal is not null)
        {
            _bellyDecal.Visible = false;
        }

        _visibleAny = false;
    }

    private void TryAddWheel(
        Node3D owner, string aircraftId, Node3D? gearNode, bool isSecondary, string name)
    {
        if (gearNode is null)
        {
            return;
        }

        if (!TyreContactProbe.TryGet(aircraftId, owner, gearNode, out TyreContact tyre))
        {
            return;
        }

        AddExplicitWheel(tyre.Position, tyre.WidthM, tyre.LengthM, isSecondary, name);
    }

    private void AddExplicitWheel(
        Vector3 localContact, float tyreWidthM, float tyreLengthM, bool isSecondary, string name)
    {
        WheelFootprint footprint = WheelContactShadowModel.DeriveWheelFootprint(
            tyreWidthM, tyreLengthM, isSecondary);
        Decal decal = CreateDecal(name, _wheelAlbedo!, _wheelOrm!, normalFade: 0.65f);
        AddChild(decal);
        _wheels.Add(new WheelSlot(localContact, footprint, decal));
    }

    private static Decal CreateDecal(string name, Texture2D albedo, Texture2D orm, float normalFade)
    {
        return new Decal
        {
            Name = name,
            TopLevel = true,
            Visible = false,
            TextureAlbedo = albedo,
            TextureOrm = orm,
            AlbedoMix = 1.0f,
            NormalFade = normalFade,
            UpperFade = 0.08f,
            LowerFade = 0.08f,
            DistanceFadeEnabled = true,
            DistanceFadeBegin = 95.0f,
            DistanceFadeLength = 45.0f,
        };
    }

    private static Aabb ComputeSubtreeAabb(Node3D owner, Node root)
    {
        var bounds = new Aabb();
        bool any = false;
        var meshes = new List<MeshInstance3D>();
        TyreContactProbe.CollectMeshes(root, meshes);
        foreach (MeshInstance3D mi in meshes)
        {
            if (mi.Mesh is null)
            {
                continue;
            }

            Aabb local = mi.GetAabb();
            if (local.Size.LengthSquared() <= 1e-8f)
            {
                continue;
            }

            Transform3D toOwner = TyreContactProbe.RelativeTransform(owner, mi);
            for (int i = 0; i < 8; i++)
            {
                Vector3 c = toOwner * new Vector3(
                    (i & 1) == 0 ? local.Position.X : local.End.X,
                    (i & 2) == 0 ? local.Position.Y : local.End.Y,
                    (i & 4) == 0 ? local.Position.Z : local.End.Z);
                if (!any)
                {
                    bounds = new Aabb(c, Vector3.Zero);
                    any = true;
                }
                else
                {
                    bounds = bounds.Expand(c);
                }
            }
        }

        return bounds;
    }

    private static Basis HeadingBasis(Basis aircraftBasis, Vector3 up)
    {
        Vector3 forward = -aircraftBasis.Z;
        Vector3 flatFwd = forward - up * forward.Dot(up);
        if (flatFwd.LengthSquared() < 1e-6f)
        {
            flatFwd = Vector3.Forward - up * Vector3.Forward.Dot(up);
        }

        flatFwd = flatFwd.Normalized();
        Vector3 right = flatFwd.Cross(up).Normalized();
        Vector3 back = -flatFwd;
        return new Basis(right, up, back);
    }

    private static void EnsureTextures()
    {
        if (_wheelAlbedo is not null && _wheelOrm is not null
            && _bellyAlbedo is not null && _bellyOrm is not null)
        {
            return;
        }

        (_wheelAlbedo, _wheelOrm) = BuildContactTextures(
            plateauRadius: 0.34f, penumbraSigma: 0.46f, coreWeight: 0.78f);
        (_bellyAlbedo, _bellyOrm) = BuildContactTextures(
            plateauRadius: 0.22f, penumbraSigma: 0.58f, coreWeight: 0.50f);
    }

    private static (ImageTexture Albedo, ImageTexture Orm) BuildContactTextures(
        float plateauRadius, float penumbraSigma, float coreWeight)
    {
        Image albedoImg = Image.CreateEmpty(TextureSize, TextureSize, false, Image.Format.Rgba8);
        Image ormImg = Image.CreateEmpty(TextureSize, TextureSize, false, Image.Format.Rgba8);
        float invHalf = 2.0f / TextureSize;
        for (int y = 0; y < TextureSize; y++)
        {
            float ny = (y + 0.5f) * invHalf - 1.0f;
            for (int x = 0; x < TextureSize; x++)
            {
                float nx = (x + 0.5f) * invHalf - 1.0f;
                float r = MathF.Sqrt(nx * nx + ny * ny);
                float edgeMask = 1.0f - WheelContactShadowModel.SmoothStep(0.72f, 0.99f, r);
                // Flat-topped dark contact core under the rubber patch + smooth penumbra ring.
                float rExcess = Math.Max(0.0f, r - plateauRadius);
                float core = MathF.Exp(-(rExcess * rExcess) / (2.0f * 0.24f * 0.24f));
                float penumbra = MathF.Exp(-(r * r) / (2.0f * penumbraSigma * penumbraSigma));
                float alpha = Math.Clamp((core * coreWeight + penumbra * (1.0f - coreWeight)) * edgeMask, 0.0f, 1.0f);
                // Albedo: pure dark charcoal-black. ORM: R=0.05 deep AO, G=1.0 matte roughness, B=0.0 non-metallic
                // so sky specular and steel sheen are occluded directly underneath the tyre.
                albedoImg.SetPixel(x, y, new Color(0.008f, 0.010f, 0.012f, alpha));
                ormImg.SetPixel(x, y, new Color(0.05f, 1.0f, 0.0f, alpha));
            }
        }

        albedoImg.GenerateMipmaps();
        ormImg.GenerateMipmaps();
        return (ImageTexture.CreateFromImage(albedoImg), ImageTexture.CreateFromImage(ormImg));
    }
}
