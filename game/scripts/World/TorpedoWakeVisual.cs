using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Renders foaming surface bubble wakes behind running aerial torpedoes using a single
/// <see cref="MultiMeshInstance3D"/> and original procedural foam shader (ADR-0015 / ADR-0075).
/// Supports up to 16 simultaneous active or fading torpedo trails in flat and <c>--globe</c> modes.
/// </summary>
public sealed partial class TorpedoWakeVisual : Node3D
{
    public const int MaxTrails = 16;
    private const float TrailFadeSeconds = 14.0f;

    private struct TrailEntry
    {
        public bool Active;
        public bool WasUpdated;
        public int SlotKey;
        public Vec3 StartEnu;
        public Vec3 HeadEnu;
        public double HeadingRad;
        public float AgeFade;
    }

    private readonly TrailEntry[] _trails = new TrailEntry[MaxTrails];
    private MultiMeshInstance3D? _mmInstance;
    private MultiMesh? _mm;
    private RenderOrigin? _origin;
    private int _visibleCount;

    internal GlobeRender? Globe { get; set; }

    public int ActiveTrailCount => _visibleCount;

    public void Initialize(RenderOrigin origin)
    {
        _origin = origin;
        if (_mmInstance is not null)
        {
            return;
        }

        var quad = new QuadMesh { Size = new Vector2(1.0f, 1.0f) };
        var mat = new ShaderMaterial
        {
            Shader = new Shader { Code = WakeShaderCode },
            RenderPriority = 2,
        };
        quad.Material = mat;

        _mm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxTrails,
            VisibleInstanceCount = 0,
            Mesh = quad,
        };

        _mmInstance = new MultiMeshInstance3D
        {
            Name = "TorpedoBubbleWakes",
            Multimesh = _mm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            ExtraCullMargin = 4096.0f,
        };
        AddChild(_mmInstance);
    }

    public void Clear()
    {
        Array.Clear(_trails);
        _visibleCount = 0;
        if (_mm is not null)
        {
            _mm.VisibleInstanceCount = 0;
        }
    }

    public void UpsertWake(int slotKey, in Vec3 enuPos, double headingRad)
    {
        int existing = -1;
        int free = -1;
        int oldest = 0;
        float oldestFade = _trails[0].AgeFade;

        for (int i = 0; i < MaxTrails; i++)
        {
            if (_trails[i].Active && _trails[i].SlotKey == slotKey)
            {
                existing = i;
                break;
            }
            if (!_trails[i].Active && free < 0)
            {
                free = i;
            }
            if (_trails[i].AgeFade < oldestFade)
            {
                oldestFade = _trails[i].AgeFade;
                oldest = i;
            }
        }

        int idx = existing >= 0 ? existing : (free >= 0 ? free : oldest);
        ref TrailEntry t = ref _trails[idx];
        if (existing < 0)
        {
            t.Active = true;
            t.SlotKey = slotKey;
            t.StartEnu = enuPos;
        }

        t.HeadEnu = enuPos;
        t.HeadingRad = headingRad;
        t.AgeFade = 1.0f;
        t.WasUpdated = true;
    }

    public void SyncFromStoreSystem(StoreSystem? stores, double delta)
    {
        if (_mm is null || _origin is null)
        {
            return;
        }

        if (stores is not null)
        {
            int count = stores.ActiveTorpedoCount;
            for (int i = 0; i < count; i++)
            {
                if (stores.TryGetActiveTorpedo(i, out ActiveTorpedoSnapshot snap) && snap.InWater)
                {
                    Vec3 enu = snap.EnuPosition;
                    UpsertWake(snap.SlotIndex, in enu, snap.HeadingRad);
                }
            }
        }

        Render(delta);
    }

    public void Render(double delta)
    {
        if (_mm is null || _origin is null)
        {
            return;
        }

        float dt = (float)System.Math.Clamp(delta, 0.0, 0.25);
        int outCount = 0;

        for (int i = 0; i < MaxTrails; i++)
        {
            ref TrailEntry t = ref _trails[i];
            if (!t.Active)
            {
                continue;
            }

            if (!t.WasUpdated)
            {
                t.AgeFade -= dt / TrailFadeSeconds;
                if (t.AgeFade <= 0.0f)
                {
                    t.Active = false;
                    continue;
                }
            }

            Vec3 midEnu = new(
                0.5 * (t.StartEnu.X + t.HeadEnu.X),
                0.5 * (t.StartEnu.Y + t.HeadEnu.Y),
                System.Math.Max(t.StartEnu.Z, t.HeadEnu.Z) + 0.35);
            double dx = t.HeadEnu.X - t.StartEnu.X;
            double dy = t.HeadEnu.Y - t.StartEnu.Y;
            float len = MathF.Max(8.0f, (float)System.Math.Sqrt(dx * dx + dy * dy));
            float width = MathF.Min(12.0f, 3.2f + len * 0.012f);

            Vector3 worldMid;
            Vector3 up;
            Vector3 fwd;
            if (Globe is not null)
            {
                GlobeGeodesy.Frame f = Globe.SurfaceAt(midEnu.X, midEnu.Y);
                worldMid = Globe.EcefPosition(f.Origin + f.Up * 0.35);
                up = Globe.EcefVector(f.Up).Normalized();
                Vec3 fwdEnu = new(System.Math.Sin(t.HeadingRad), System.Math.Cos(t.HeadingRad), 0.0);
                fwd = Globe.EcefVector(f.ToEcefVector(fwdEnu)).Normalized();
            }
            else
            {
                worldMid = SimBridge.ToGodot(midEnu, _origin);
                up = Vector3.Up;
                fwd = new Vector3((float)System.Math.Sin(t.HeadingRad), 0.0f, -(float)System.Math.Cos(t.HeadingRad)).Normalized();
            }

            Vector3 right = fwd.Cross(up).Normalized();
            fwd = up.Cross(right).Normalized();
            var basis = new Basis(right * width, fwd * len, up);
            _mm.SetInstanceTransform(outCount, new Transform3D(basis, worldMid));
            _mm.SetInstanceCustomData(outCount, new Color(t.AgeFade, len * 0.01f, 0.0f, 0.0f));
            outCount++;
        }

        for (int i = 0; i < MaxTrails; i++)
        {
            _trails[i].WasUpdated = false;
        }

        _visibleCount = outCount;
        _mm.VisibleInstanceCount = outCount;
    }

    private const string WakeShaderCode = """
shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_draw_never;

varying vec2 v_uv;
varying float v_fade;
varying float v_len_scale;

void vertex() {
    v_uv = UV;
    v_fade = INSTANCE_CUSTOM.r;
    v_len_scale = max(0.2, INSTANCE_CUSTOM.g);
}

void fragment() {
    // Godot QuadMesh UV.y = 0 is +Y (torpedo head), UV.y = 1 is -Y (tail).
    float head_t = 1.0 - v_uv.y;
    float across = abs(v_uv.x - 0.5) * 2.0;
    float spread = mix(1.0, 0.34, head_t);
    float edge = smoothstep(spread, spread * 0.18, across);
    float tail_fade = smoothstep(0.0, 0.25, head_t);
    float head_boost = smoothstep(0.75, 1.0, head_t) * 0.35;
    float boil = 0.68 + 0.32 * sin(head_t * 42.0 * v_len_scale - TIME * 9.0)
        * cos(across * 14.0 + head_t * 23.0);
    float alpha = clamp((edge * tail_fade * boil + head_boost * edge) * v_fade * 0.78, 0.0, 0.90);
    ALBEDO = mix(vec3(0.76, 0.86, 0.90), vec3(0.95, 0.98, 1.0), edge * 0.65);
    ALPHA = alpha;
}
""";
}
