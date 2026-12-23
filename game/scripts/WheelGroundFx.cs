using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game;

/// <summary>
/// Fleet-wide visual-only wheel-ground contact effects across all 26 flyable aircraft
/// (dry touchdown tire smoke bursts, wet runway wheel spray rooster-tails, and dry
/// unpaved/PSP/desert propwash &amp; tire dust). Uses a fixed-capacity (<c>64</c> puffs)
/// world-space <see cref="MultiMeshInstance3D"/> (<c>TopLevel = true</c>) with zero
/// per-frame managed heap allocations and strict <c>Visible = false</c> when inactive.
/// </summary>
public sealed partial class WheelGroundFx : Node3D
{
    public const int MaxPuffs = 64;

    private const float SpawnHeightAboveGroundM = 0.15f;

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";
    private static readonly StringName NightFactorParam = "night_factor";

    private static readonly Aabb WorldFxBounds = new(
        new Vector3(-50_000.0f, -50_000.0f, -50_000.0f),
        new Vector3(100_000.0f, 100_000.0f, 100_000.0f));

    private struct GroundPuff
    {
        public bool Active;
        public Vector3 Pos;
        public Vector3 Vel;
        public float Age;
        public float Lifetime;
        public float StartScale;
        public float EndScale;
        public float Kind;     // 0 = tire smoke, 1 = wet spray, 2 = earth/sand dust
        public float Seed;
        public float Opacity;
        public float Warmth;
        public float DragRate;
        public float UpAccel;
        public float FloorY;
    }

    private readonly GroundPuff[] _puffs = new GroundPuff[MaxPuffs];
    private int _cursor;
    private int _activeCount;

    private MultiMesh _puffMm = null!;
    private MultiMeshInstance3D _puffNode = null!;
    private ShaderMaterial? _material;
    private bool _built;

    // Measured wheel anchors in owner-local space (at deployed landing-gear rest pose).
    private Vector3 _mainLeftLocal = new(-1.05f, -1.50f, -0.65f);
    private Vector3 _mainRightLocal = new(1.05f, -1.50f, -0.65f);
    private Vector3 _tailWheelLocal = new(0.0f, -0.65f, 4.40f);
    private bool _hasTailWheel;
    private float _airframeScale = 1.0f;
    private bool _isJet;
    private bool _galleryDisabled;

    // Pure model state + continuous emission accumulators (zero allocations).
    private WheelGroundFxModel.WheelGroundFxState _modelState;
    private float _spinupAccum;
    private float _mainRollAccum;
    private float _tailRollAccum;
    private float _propwashAccum;
    private uint _rng = 0x71E5C0DEu;

    // Floating-origin rebase tracking.
    private bool _hasPrevPose;
    private Vec3 _prevSimPos;
    private Vector3 _prevRenderOriginPos;

    // Cached ground surface & airfield classification (O(1) steady-state, zero allocations).
    private IGroundSurface? _lastGround;
    private RenderOrigin? _lastOrigin;
    private double _lastAglMeters;
    private bool _hasGroundContext;
    private GroundSurfaceKind _surfaceKind = GroundSurfaceKind.UnpavedPsp;
    private int _cachedAirfieldIndex = -2;
    private IReadOnlyList<AirfieldPlacementSpec>? _cachedAirfieldSource;
    private AirfieldProfileLibrary? _profileLibrary;
    private string? _profileOverride;
    private string? _surfaceOverride;

    // Atmosphere uniform dirty-check revision.
    private int _lastAtmosphereRevision = -1;

    /// <summary>Number of currently active visual puffs (for diagnostics).</summary>
    public int ActivePuffCount => _activeCount;

    /// <summary>True when the world-space MultiMesh is currently visible.</summary>
    public bool FxVisible => _built && _puffNode.Visible;

    public void Build(
        Node3D owner,
        string aircraftId,
        Node3D? gearMainLeft,
        Node3D? gearMainRight,
        Node3D? gearTail,
        bool isJet,
        FleetCombatFxModel.AirframeFxBounds fxBounds,
        Node3D? fallbackRoot = null)
    {
        if (_built)
        {
            return;
        }

        _isJet = isJet;
        _rng = 0x71E5C0DEu ^ (uint)GetInstanceId() ^ (uint)StringComparer.Ordinal.GetHashCode(aircraftId ?? "");
        if (_rng == 0)
        {
            _rng = 0x71E5C0DEu;
        }

        ReadAirfieldOverridesOnce();
        _profileLibrary = Airfield.LoadProfileLibrary();

        MeasureWheelAnchors(owner, gearMainLeft, gearMainRight, gearTail, fxBounds, fallbackRoot);

        // Never hold static strong references to Godot resources (avoids exit RID leak warnings).
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/wheel_ground_fx.gdshader");
        var quad = new QuadMesh { Size = Vector2.One };
        if (shader is not null)
        {
            _material = new ShaderMaterial
            {
                Shader = shader,
                RenderPriority = 1,
            };
        }

        _puffMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxPuffs,
            VisibleInstanceCount = 0,
            Mesh = quad,
        };

        _puffNode = new MultiMeshInstance3D
        {
            Name = "WheelGroundFxMesh",
            TopLevel = true,
            GlobalTransform = Transform3D.Identity,
            Multimesh = _puffMm,
            MaterialOverride = _material,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = WorldFxBounds,
            ExtraCullMargin = 16_384.0f,
            Visible = false,
        };
        AddChild(_puffNode);
        _built = true;
    }

    /// <summary>
    /// Updates cached terrain/airfield context from <see cref="AircraftVisual.UpdateGroundContact"/>
    /// so puff spawn heights stay locked to the runway surface and dust obeys paved vs unpaved strips.
    /// </summary>
    public void UpdateGroundContext(
        IGroundSurface ground, RenderOrigin origin, Vec3 positionEnu, double aglMeters)
    {
        _lastGround = ground;
        _lastOrigin = origin;
        _lastAglMeters = aglMeters;
        _hasGroundContext = true;

        IReadOnlyList<AirfieldPlacementSpec> airfields = ground is AirfieldSurface surface
            ? surface.Airfields
            : Airfield.RegisteredAirfields;
        UpdateSurfaceKind(airfields, positionEnu.X, positionEnu.Y);
    }

    /// <summary>
    /// Disables emission and hides all puffs (used by Gallery / static showcase mode).
    /// </summary>
    public void HideAndClear(bool disableForGallery = false)
    {
        if (disableForGallery)
        {
            _galleryDisabled = true;
        }

        ClearPuffs();
        _modelState.Reset();
        _spinupAccum = 0.0f;
        _mainRollAccum = 0.0f;
        _tailRollAccum = 0.0f;
        _propwashAccum = 0.0f;
        _hasPrevPose = false;
    }

    /// <summary>Clears active puffs and resets state on respawn/reset.</summary>
    public void ResetState()
    {
        _galleryDisabled = false;
        ClearPuffs();
        _modelState.Reset();
        _spinupAccum = 0.0f;
        _mainRollAccum = 0.0f;
        _tailRollAccum = 0.0f;
        _propwashAccum = 0.0f;
        _hasPrevPose = false;
        _cachedAirfieldIndex = -2;
    }

    /// <summary>
    /// Steps visual-only wheel ground FX from authoritative sim telemetry. Called strictly
    /// from <see cref="AircraftVisual.UpdateFrom"/> (never in Gallery static showcase mode).
    /// Zero managed heap allocations.
    /// </summary>
    public void UpdateFrom(
        AircraftSimulator sim, Transform3D aircraftGlobal, double delta, double throttleControl)
    {
        if (!_built)
        {
            return;
        }

        if (_galleryDisabled || !IsVisibleInTree())
        {
            if (_activeCount > 0 || _puffNode.Visible)
            {
                ClearPuffs();
            }
            return;
        }

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        if (dt <= 0.0f || !float.IsFinite(dt))
        {
            return;
        }

        SyncFloatingOrigin(sim.State.Position, aircraftGlobal.Origin);

        if (!_hasGroundContext)
        {
            UpdateSurfaceKind(Airfield.RegisteredAirfields, sim.State.Position.X, sim.State.Position.Y);
        }

        // Compute sanitized ground-contact metrics without allocations.
        Vec3 velEnu = sim.State.VelocityEnu;
        float groundSpeedMs = (float)Math.Sqrt(velEnu.X * velEnu.X + velEnu.Y * velEnu.Y);
        float sinkRateMs = (float)Math.Max(0.0, -velEnu.Z);
        float aglMeters = _hasGroundContext
            ? (float)Math.Max(0.0, _lastAglMeters)
            : (sim.Telemetry.OnGround ? 1.5f : 50.0f);

        float rpmNorm = ComputeNormalizedRpm(sim);
        float throttle = (float)Math.Clamp(throttleControl, 0.0, 1.0);

        PrecipitationController.PrecipitationSnapshot precip = PrecipitationController.Current;
        float rainIntensity = precip.Active ? precip.RainIntensity : 0.0f;
        float snowIntensity = precip.Active ? precip.SnowIntensity : 0.0f;

        var input = new WheelGroundFxModel.WheelGroundFxInput(
            OnGround: sim.Telemetry.OnGround,
            GroundSpeedMs: groundSpeedMs,
            SinkRateMs: sinkRateMs,
            AltitudeAglMeters: aglMeters,
            GearPosition: (float)sim.GearPosition,
            Throttle: throttle,
            PropellerRpmNorm: rpmNorm,
            RainIntensity: rainIntensity,
            SnowIntensity: snowIntensity,
            Surface: _surfaceKind,
            AirframeScale: _airframeScale,
            IsJet: _isJet,
            GalleryMode: _galleryDisabled,
            DeltaSeconds: dt);

        WheelGroundFxModel.WheelGroundFxStep step = WheelGroundFxModel.Step(ref _modelState, in input);

        // Fast zero-cost exit when airborne / parked idle and no lingering puffs remain.
        if (!step.AnyEmission && _activeCount == 0)
        {
            if (_puffNode.Visible)
            {
                _puffMm.VisibleInstanceCount = 0;
                _puffNode.Visible = false;
            }
            return;
        }

        // Local vertical & horizontal runway basis (works identically in flat and --globe modes).
        Vector3 up = Vector3.Up;
        if (_lastOrigin?.Globe is { } globe)
        {
            up = globe.Orientation(sim.State.Position, Basis.Identity).Y.Normalized();
        }

        Vector3 fwdHoriz = -aircraftGlobal.Basis.Z;
        fwdHoriz -= up * fwdHoriz.Dot(up);
        if (fwdHoriz.LengthSquared() < 1e-6f)
        {
            fwdHoriz = Vector3.Forward - up * Vector3.Forward.Dot(up);
        }
        fwdHoriz = fwdHoriz.Normalized();
        Vector3 rightHoriz = fwdHoriz.Cross(up).Normalized();

        Vec3 velBody = sim.State.Orientation.InverseRotate(velEnu);
        Vector3 groundVelWorld = fwdHoriz * (float)velBody.X + rightHoriz * (float)velBody.Y;

        Vec3 windEnu = sim.WindVelocityEnu;
        Vector3 windWorld = _lastOrigin?.Globe is null
            ? new Vector3((float)windEnu.X, 0.0f, (float)-windEnu.Y)
            : Vector3.Zero;

        AdvancePuffs(dt, up, windWorld);

        if (step.Touchdown.Triggered || step.Touchdown.SpinupActive)
        {
            EmitTouchdownSmoke(step.Touchdown, aircraftGlobal, groundVelWorld, fwdHoriz, rightHoriz, up, dt);
        }
        else
        {
            _spinupAccum = 0.0f;
        }

        if (step.Roll.Active)
        {
            EmitGroundRoll(step.Roll, aircraftGlobal, groundVelWorld, fwdHoriz, rightHoriz, up, dt);
        }
        else
        {
            _mainRollAccum = 0.0f;
            _tailRollAccum = 0.0f;
            _propwashAccum = 0.0f;
        }

        UploadVisiblePuffs();
    }

    private void EmitTouchdownSmoke(
        in WheelGroundFxModel.TouchdownBurst burst,
        Transform3D aircraftGlobal,
        Vector3 groundVelWorld,
        Vector3 fwdHoriz,
        Vector3 rightHoriz,
        Vector3 up,
        float dt)
    {
        int countPerWheel = burst.Triggered ? burst.ImmediatePuffsPerMainWheel : 0;
        if (burst.SpinupActive && burst.SpinupRatePerMainWheel > 0.0f)
        {
            _spinupAccum += burst.SpinupRatePerMainWheel * dt;
            int extra = (int)_spinupAccum;
            if (extra > 0)
            {
                _spinupAccum -= extra;
                countPerWheel += Math.Min(extra, 3);
            }
        }

        if (countPerWheel <= 0)
        {
            return;
        }

        Vector3 leftBase = ResolveWheelSpawnPos(aircraftGlobal, _mainLeftLocal, up, out float leftFloorY);
        Vector3 rightBase = ResolveWheelSpawnPos(aircraftGlobal, _mainRightLocal, up, out float rightFloorY);

        for (int i = 0; i < countPerWheel; i++)
        {
            float stagger = countPerWheel > 1 ? (float)i / (countPerWheel - 1) : 0.0f;
            SpawnTouchdownPuff(leftBase, leftFloorY, -1.0f, stagger, in burst, groundVelWorld, fwdHoriz, rightHoriz, up);
            SpawnTouchdownPuff(rightBase, rightFloorY, 1.0f, stagger, in burst, groundVelWorld, fwdHoriz, rightHoriz, up);
        }
    }

    private void SpawnTouchdownPuff(
        Vector3 wheelBase,
        float floorY,
        float sideSign,
        float stagger,
        in WheelGroundFxModel.TouchdownBurst burst,
        Vector3 groundVelWorld,
        Vector3 fwdHoriz,
        Vector3 rightHoriz,
        Vector3 up)
    {
        float aftJitter = (0.12f + stagger * 0.75f + NextFloat() * 0.35f) * _airframeScale;
        float latJitter = (NextFloat() - 0.5f) * 0.36f * _airframeScale;
        float upJitter = NextFloat() * 0.14f * _airframeScale;
        Vector3 pos = wheelBase - fwdHoriz * aftJitter + rightHoriz * latJitter + up * upJitter;

        // Lingering runway puff: retains a small fraction of aircraft roll velocity so
        // the crisp white-grey rubber burst visibly blooms behind the tyres over the tarmac.
        float outward = sideSign * burst.OutwardSpreadMetersPerSec * (0.45f + NextFloat() * 0.75f);
        float sideNoise = (NextFloat() - 0.5f) * 0.90f;
        Vector3 vel = groundVelWorld * 0.22f
            - fwdHoriz * (burst.AftSpeedMetersPerSec * (0.65f + NextFloat() * 0.55f))
            + rightHoriz * (outward + sideNoise)
            + up * (burst.UpSpeedMetersPerSec * (0.65f + NextFloat() * 0.65f));

        PushPuff(new GroundPuff
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = burst.LifetimeSeconds * (0.88f + NextFloat() * 0.24f),
            StartScale = burst.StartScaleMeters * (0.85f + NextFloat() * 0.30f),
            EndScale = burst.EndScaleMeters * (0.85f + NextFloat() * 0.32f),
            Kind = (float)WheelPuffKind.TireSmoke,
            Seed = NextFloat(),
            Opacity = burst.Opacity * (0.88f + NextFloat() * 0.18f),
            Warmth = 0.0f,
            DragRate = 2.35f,
            UpAccel = 0.55f,
            FloorY = floorY,
        });
    }

    private void EmitGroundRoll(
        in WheelGroundFxModel.GroundRollEmission roll,
        Transform3D aircraftGlobal,
        Vector3 groundVelWorld,
        Vector3 fwdHoriz,
        Vector3 rightHoriz,
        Vector3 up,
        float dt)
    {
        bool isSpray = roll.Kind == WheelPuffKind.WetSpray;

        if (roll.MainWheelRatePerSec > 0.0f)
        {
            _mainRollAccum += roll.MainWheelRatePerSec * dt;
            int toSpawn = (int)_mainRollAccum;
            if (toSpawn > 0)
            {
                _mainRollAccum -= toSpawn;
                if (toSpawn > 3)
                {
                    toSpawn = 3;
                    _mainRollAccum = 0.0f;
                }

                Vector3 leftBase = ResolveWheelSpawnPos(aircraftGlobal, _mainLeftLocal, up, out float leftFloorY);
                Vector3 rightBase = ResolveWheelSpawnPos(aircraftGlobal, _mainRightLocal, up, out float rightFloorY);

                for (int i = 0; i < toSpawn; i++)
                {
                    SpawnMainRollPuff(leftBase, leftFloorY, -1.0f, isSpray, in roll, groundVelWorld, fwdHoriz, rightHoriz, up);
                    SpawnMainRollPuff(rightBase, rightFloorY, 1.0f, isSpray, in roll, groundVelWorld, fwdHoriz, rightHoriz, up);
                }
            }
        }

        if (_hasTailWheel && roll.TailWheelRatePerSec > 0.0f)
        {
            _tailRollAccum += roll.TailWheelRatePerSec * dt;
            int toSpawn = (int)_tailRollAccum;
            if (toSpawn > 0)
            {
                _tailRollAccum -= toSpawn;
                if (toSpawn > 2)
                {
                    toSpawn = 2;
                    _tailRollAccum = 0.0f;
                }

                Vector3 tailBase = ResolveWheelSpawnPos(aircraftGlobal, _tailWheelLocal, up, out float tailFloorY);
                for (int i = 0; i < toSpawn; i++)
                {
                    SpawnTailRollPuff(tailBase, tailFloorY, isSpray, in roll, groundVelWorld, fwdHoriz, rightHoriz, up);
                }
            }
        }

        if (!isSpray && roll.PropwashRatePerSec > 0.0f)
        {
            _propwashAccum += roll.PropwashRatePerSec * dt;
            int toSpawn = (int)_propwashAccum;
            if (toSpawn > 0)
            {
                _propwashAccum -= toSpawn;
                if (toSpawn > 2)
                {
                    toSpawn = 2;
                    _propwashAccum = 0.0f;
                }

                Vector3 leftBase = ResolveWheelSpawnPos(aircraftGlobal, _mainLeftLocal, up, out float leftFloorY);
                Vector3 rightBase = ResolveWheelSpawnPos(aircraftGlobal, _mainRightLocal, up, out float rightFloorY);
                Vector3 midBase = (leftBase + rightBase) * 0.5f;
                float midFloorY = MathF.Min(leftFloorY, rightFloorY);
                float halfTrack = MathF.Max(0.8f, (rightBase - leftBase).Length() * 0.5f);

                for (int i = 0; i < toSpawn; i++)
                {
                    float side = NextFloat() < 0.5f ? -1.0f : 1.0f;
                    float lateralOff = side * halfTrack * (0.45f + NextFloat() * 0.85f);
                    float aftOff = (1.15f + NextFloat() * 1.45f) * _airframeScale;
                    Vector3 pos = midBase - fwdHoriz * aftOff + rightHoriz * lateralOff + up * (NextFloat() * 0.22f);

                    Vector3 vel = groundVelWorld * 0.22f
                        - fwdHoriz * (roll.AftSpeedMetersPerSec * (0.85f + NextFloat() * 0.50f))
                        + rightHoriz * (side * roll.SpreadMetersPerSec * (0.60f + NextFloat() * 0.65f))
                        + up * (roll.UpSpeedMetersPerSec * (0.70f + NextFloat() * 0.70f));

                    PushPuff(new GroundPuff
                    {
                        Active = true,
                        Pos = pos,
                        Vel = vel,
                        Age = 0.0f,
                        Lifetime = roll.LifetimeSeconds * (0.90f + NextFloat() * 0.28f),
                        StartScale = roll.StartScaleMeters * (1.05f + NextFloat() * 0.30f),
                        EndScale = roll.EndScaleMeters * (1.05f + NextFloat() * 0.32f),
                        Kind = (float)WheelPuffKind.EarthDust,
                        Seed = NextFloat(),
                        Opacity = roll.Opacity * (0.76f + NextFloat() * 0.20f),
                        Warmth = roll.WarmthTint,
                        DragRate = 1.85f,
                        UpAccel = 0.45f,
                        FloorY = midFloorY,
                    });
                }
            }
        }
    }

    private void SpawnMainRollPuff(
        Vector3 wheelBase,
        float floorY,
        float sideSign,
        bool isSpray,
        in WheelGroundFxModel.GroundRollEmission roll,
        Vector3 groundVelWorld,
        Vector3 fwdHoriz,
        Vector3 rightHoriz,
        Vector3 up)
    {
        float aftOff = (0.24f + NextFloat() * 0.48f) * _airframeScale;
        float latOff = (NextFloat() - 0.5f) * 0.26f * _airframeScale;
        Vector3 pos = wheelBase - fwdHoriz * aftOff + rightHoriz * latOff + up * (NextFloat() * 0.10f);

        Vector3 vel;
        float dragRate;
        float upAccel;
        if (isSpray)
        {
            // Twin rooster-tail mist plumes arcing aft and upward from both main tracks.
            vel = groundVelWorld * 0.42f
                - fwdHoriz * (roll.AftSpeedMetersPerSec * (0.72f + NextFloat() * 0.42f))
                + rightHoriz * (sideSign * roll.SpreadMetersPerSec * (0.32f + NextFloat() * 0.58f)
                    + (NextFloat() - 0.5f) * 0.50f)
                + up * (roll.UpSpeedMetersPerSec * (0.75f + NextFloat() * 0.48f));
            dragRate = 2.05f;
            upAccel = -2.45f; // gentle ballistic arc over the wet runway
        }
        else
        {
            // Dry unpaved tire dust billowing behind and slightly outward from each wheel.
            vel = groundVelWorld * 0.26f
                - fwdHoriz * (roll.AftSpeedMetersPerSec * (0.55f + NextFloat() * 0.45f))
                + rightHoriz * (sideSign * roll.SpreadMetersPerSec * (0.40f + NextFloat() * 0.65f)
                    + (NextFloat() - 0.5f) * 0.70f)
                + up * (roll.UpSpeedMetersPerSec * (0.65f + NextFloat() * 0.65f));
            dragRate = 1.95f;
            upAccel = 0.42f;
        }

        PushPuff(new GroundPuff
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = roll.LifetimeSeconds * (0.85f + NextFloat() * 0.30f),
            StartScale = roll.StartScaleMeters * (0.85f + NextFloat() * 0.28f),
            EndScale = roll.EndScaleMeters * (0.85f + NextFloat() * 0.30f),
            Kind = (float)roll.Kind,
            Seed = NextFloat(),
            Opacity = roll.Opacity * (0.86f + NextFloat() * 0.22f),
            Warmth = roll.WarmthTint,
            DragRate = dragRate,
            UpAccel = upAccel,
            FloorY = floorY,
        });
    }

    private void SpawnTailRollPuff(
        Vector3 tailBase,
        float floorY,
        bool isSpray,
        in WheelGroundFxModel.GroundRollEmission roll,
        Vector3 groundVelWorld,
        Vector3 fwdHoriz,
        Vector3 rightHoriz,
        Vector3 up)
    {
        float aftOff = (0.20f + NextFloat() * 0.35f) * _airframeScale;
        Vector3 pos = tailBase - fwdHoriz * aftOff + rightHoriz * ((NextFloat() - 0.5f) * 0.18f);

        Vector3 vel = groundVelWorld * (isSpray ? 0.32f : 0.24f)
            - fwdHoriz * (roll.AftSpeedMetersPerSec * (0.60f + NextFloat() * 0.35f))
            + rightHoriz * ((NextFloat() - 0.5f) * roll.SpreadMetersPerSec * 0.70f)
            + up * (roll.UpSpeedMetersPerSec * (isSpray ? 0.55f : 0.50f) * (0.75f + NextFloat() * 0.45f));

        PushPuff(new GroundPuff
        {
            Active = true,
            Pos = pos,
            Vel = vel,
            Age = 0.0f,
            Lifetime = roll.LifetimeSeconds * 0.78f * (0.88f + NextFloat() * 0.24f),
            StartScale = roll.StartScaleMeters * 0.62f,
            EndScale = roll.EndScaleMeters * 0.66f,
            Kind = (float)roll.Kind,
            Seed = NextFloat(),
            Opacity = roll.Opacity * 0.68f,
            Warmth = roll.WarmthTint,
            DragRate = isSpray ? 2.30f : 2.05f,
            UpAccel = isSpray ? -2.20f : 0.30f,
            FloorY = floorY,
        });
    }

    private Vector3 ResolveWheelSpawnPos(
        Transform3D aircraftGlobal, Vector3 localContact, Vector3 up, out float floorY)
    {
        Vector3 wheelWorld = aircraftGlobal * localContact;
        if (_lastGround is not null && _lastOrigin is not null)
        {
            Vec3 wheelEnu = SimBridge.ToSim(wheelWorld, _lastOrigin);
            double groundH = _lastGround.HeightAt(wheelEnu.X, wheelEnu.Y);
            Vector3 groundPos = SimBridge.ToGodot(new Vec3(wheelEnu.X, wheelEnu.Y, groundH), _lastOrigin);
            Vector3 anchored = groundPos + up * SpawnHeightAboveGroundM;
            floorY = anchored.Y - 0.05f;
            return anchored;
        }

        Vector3 fallback = wheelWorld + up * SpawnHeightAboveGroundM;
        floorY = fallback.Y - 0.05f;
        return fallback;
    }

    private void PushPuff(in GroundPuff puff)
    {
        int idx = _cursor;
        _cursor = (_cursor + 1) % MaxPuffs;
        if (!_puffs[idx].Active)
        {
            _activeCount++;
        }
        _puffs[idx] = puff;
    }

    private void AdvancePuffs(float dt, Vector3 up, Vector3 windWorld)
    {
        if (_activeCount == 0)
        {
            return;
        }

        bool flatUp = _lastOrigin?.Globe is null;
        int alive = 0;
        for (int i = 0; i < MaxPuffs; i++)
        {
            if (!_puffs[i].Active)
            {
                continue;
            }

            _puffs[i].Age += dt;
            if (_puffs[i].Age >= _puffs[i].Lifetime)
            {
                _puffs[i].Active = false;
                continue;
            }

            float normAge = _puffs[i].Age / _puffs[i].Lifetime;
            float drag = MathF.Exp(-_puffs[i].DragRate * dt);
            float phase = _puffs[i].Seed * 6.2831853f + normAge * 4.2f;

            Vector3 v = _puffs[i].Vel * drag;
            v += up * (_puffs[i].UpAccel * dt);
            v.X += (MathF.Sin(phase) * 0.45f + windWorld.X * 0.35f) * dt;
            v.Z += (MathF.Cos(phase * 1.17f) * 0.45f + windWorld.Z * 0.35f) * dt;

            Vector3 pos = _puffs[i].Pos + v * dt;
            if (flatUp && pos.Y < _puffs[i].FloorY)
            {
                pos.Y = _puffs[i].FloorY;
                if (v.Y < 0.0f)
                {
                    v.Y = 0.0f;
                }
            }

            _puffs[i].Vel = v;
            _puffs[i].Pos = pos;
            alive++;
        }

        _activeCount = alive;
    }

    private void UploadVisiblePuffs()
    {
        int visible = 0;
        for (int k = 0; k < MaxPuffs; k++)
        {
            // Upload oldest -> newest so fresh dense puffs near the wheel layer cleanly over wake.
            int idx = (_cursor + k) % MaxPuffs;
            if (!_puffs[idx].Active)
            {
                continue;
            }

            float normAge = _puffs[idx].Age / _puffs[idx].Lifetime;
            float expand = MathF.Pow(normAge, 0.58f);
            float scale = Mathf.Lerp(_puffs[idx].StartScale, _puffs[idx].EndScale, expand);

            _puffMm.SetInstanceTransform(visible, new Transform3D(Basis.FromScale(Vector3.One * scale), _puffs[idx].Pos));
            _puffMm.SetInstanceColor(visible, new Color(_puffs[idx].Warmth, 0.0f, 0.0f, 1.0f));
            _puffMm.SetInstanceCustomData(visible, new Color(normAge, _puffs[idx].Kind, _puffs[idx].Seed, _puffs[idx].Opacity));
            visible++;
        }

        _puffMm.VisibleInstanceCount = visible;
        bool show = visible > 0 && IsVisibleInTree();
        _puffNode.Visible = show;
        if (show)
        {
            SyncLightingUniformsIfDirty();
        }
    }

    private void SyncLightingUniformsIfDirty()
    {
        if (_material is null)
        {
            return;
        }

        int rev = SkyAtmosphereModel.CurrentRevision;
        if (rev == _lastAtmosphereRevision)
        {
            return;
        }
        _lastAtmosphereRevision = rev;

        SkyAtmosphereState state = SkyAtmosphereModel.Current;
        (float sx, float sy, float sz) = !SkyAtmosphereApplier.SunIsMainLight(in state)
            ? SkyAtmosphereModel.CurrentMoonDirection
            : SkyAtmosphereModel.CurrentSunDirection;

        _material.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
        _material.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(state.DirectionalLightColor));
        _material.SetShaderParameter(SunEnergyParam, state.DirectionalLightEnergy);
        _material.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(state.SkyHorizonColor));
        _material.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(state.SkyTopColor));
        _material.SetShaderParameter(NightFactorParam, state.NightFactor);
    }

    private void SyncFloatingOrigin(Vec3 simPos, Vector3 renderOriginPos)
    {
        if (!_hasPrevPose)
        {
            _hasPrevPose = true;
            _prevSimPos = simPos;
            _prevRenderOriginPos = renderOriginPos;
            return;
        }

        Vector3 expectedDelta = SimBridge.ToGodot(simPos - _prevSimPos);
        Vector3 actualDelta = renderOriginPos - _prevRenderOriginPos;
        Vector3 shift = actualDelta - expectedDelta;
        _prevSimPos = simPos;
        _prevRenderOriginPos = renderOriginPos;

        float shiftSq = shift.LengthSquared();
        if (shiftSq < 1.0f || _activeCount == 0)
        {
            return;
        }

        // Preserve lingering runway puffs seamlessly across 4 km / --globe origin rebases;
        // clear cleanly on teleports / respawns (> 6.3 km jump).
        if (shiftSq <= 40_000_000.0f)
        {
            for (int i = 0; i < MaxPuffs; i++)
            {
                if (_puffs[i].Active)
                {
                    _puffs[i].Pos += shift;
                    _puffs[i].FloorY += shift.Y;
                }
            }
        }
        else
        {
            ClearPuffs();
            _modelState.Reset();
        }
    }

    private void ClearPuffs()
    {
        if (_activeCount > 0)
        {
            Array.Clear(_puffs);
            _activeCount = 0;
        }

        if (_built)
        {
            _puffMm.VisibleInstanceCount = 0;
            _puffNode.Visible = false;
        }
    }

    private void UpdateSurfaceKind(IReadOnlyList<AirfieldPlacementSpec> airfields, double east, double north)
    {
        if (!ReferenceEquals(_cachedAirfieldSource, airfields))
        {
            _cachedAirfieldSource = airfields;
            _cachedAirfieldIndex = -2;
        }

        // Fast O(1) path: verify cached airfield bounding box first.
        if (_cachedAirfieldIndex >= 0 && _cachedAirfieldIndex < airfields.Count)
        {
            if (IsInsideAirfieldArea(airfields[_cachedAirfieldIndex], east, north))
            {
                return;
            }
        }

        int matched = -1;
        for (int i = 0; i < airfields.Count; i++)
        {
            if (IsInsideAirfieldArea(airfields[i], east, north))
            {
                matched = i;
                break;
            }
        }

        if (matched == _cachedAirfieldIndex)
        {
            return;
        }

        _cachedAirfieldIndex = matched;
        AirfieldProfileLibrary lib = _profileLibrary ?? AirfieldProfileLibrary.Fallback;
        if (matched >= 0)
        {
            AirfieldPlacementSpec spec = airfields[matched];
            AirfieldSurfaceProfile profile = spec.IsDefault
                ? lib.Resolve(null, _profileOverride, _surfaceOverride)
                : lib.Resolve(null, profileOverride: spec.ProfileId, surfaceOverride: null);
            _surfaceKind = WheelGroundFxModel.ClassifySurface(profile.Id, profile.Surface, onAirfield: true);
        }
        else
        {
            _surfaceKind = WheelGroundFxModel.ClassifySurface(_profileOverride, AirfieldSurfaceType.Grass, onAirfield: false);
        }
    }

    private static bool IsInsideAirfieldArea(in AirfieldPlacementSpec spec, double east, double north)
    {
        double de = east - spec.CenterEast;
        double dn = north - spec.CenterNorth;
        if (Math.Abs(de) > spec.ClearBoundingHalfEast + 80.0
            || Math.Abs(dn) > spec.ClearBoundingHalfNorth + 80.0)
        {
            return false;
        }

        double along = de * spec.FwdE + dn * spec.FwdN;
        double across = de * spec.RightE + dn * spec.RightN;
        return Math.Abs(along) <= spec.LengthMeters * 0.5 + 110.0
            && Math.Abs(across) <= spec.HalfWidthMeters + 140.0;
    }

    private void ReadAirfieldOverridesOnce()
    {
        string[] args = OS.GetCmdlineUserArgs();
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (string.Equals(args[i], "--airfield-profile", StringComparison.Ordinal))
            {
                _profileOverride = args[i + 1];
            }
            else if (string.Equals(args[i], "--airfield-surface", StringComparison.Ordinal))
            {
                _surfaceOverride = args[i + 1];
            }
        }
    }

    private static float ComputeNormalizedRpm(AircraftSimulator sim)
    {
        int count = Math.Max(1, sim.EngineCount);
        double sumRpm = 0.0;
        for (int i = 0; i < count; i++)
        {
            sumRpm += sim.EngineRpmAt(i);
        }
        double avgRpm = sumRpm / count;
        double idle = sim.Definition.IdleRpm;
        double max = sim.Definition.MaxRpm;
        double span = Math.Max(max - idle, 400.0);
        return (float)Math.Clamp((avgRpm - idle) / span, 0.0, 1.0);
    }

    private void MeasureWheelAnchors(
        Node3D owner,
        Node3D? gearMainLeft,
        Node3D? gearMainRight,
        Node3D? gearTail,
        FleetCombatFxModel.AirframeFxBounds fxBounds,
        Node3D? fallbackRoot)
    {
        Aabb bodyAabb = ComputeSubtreeAabb(owner, fallbackRoot ?? owner);
        float wingSpanM = fxBounds.WingtipX > 0.5f
            ? fxBounds.WingtipX * 2.0f
            : (bodyAabb.Size.LengthSquared() > 1e-4f ? Mathf.Clamp(bodyAabb.Size.X, 6.0f, 36.0f) : 11.2f);
        float fuselageLengthM = bodyAabb.Size.LengthSquared() > 1e-4f
            ? Mathf.Clamp(bodyAabb.Size.Z, 6.0f, 28.0f)
            : 9.0f;
        _airframeScale = WheelGroundFxModel.ComputeAirframeScale(wingSpanM);

        bool hasLeft = gearMainLeft is not null && TryMeasureTyreBottom(owner, gearMainLeft, out _mainLeftLocal);
        bool hasRight = gearMainRight is not null && TryMeasureTyreBottom(owner, gearMainRight, out _mainRightLocal);
        _hasTailWheel = gearTail is not null && TryMeasureTyreBottom(owner, gearTail, out _tailWheelLocal);

        if (hasLeft && !hasRight)
        {
            _mainRightLocal = new Vector3(-_mainLeftLocal.X, _mainLeftLocal.Y, _mainLeftLocal.Z);
            hasRight = true;
        }
        else if (hasRight && !hasLeft)
        {
            _mainLeftLocal = new Vector3(-_mainRightLocal.X, _mainRightLocal.Y, _mainRightLocal.Z);
            hasLeft = true;
        }

        if (!hasLeft || !hasRight)
        {
            float halfTrack = Mathf.Clamp(wingSpanM * 0.10f, 0.85f, 3.2f);
            float lowestY = bodyAabb.Size.LengthSquared() > 1e-4f ? bodyAabb.Position.Y : -1.50f;
            _mainLeftLocal = new Vector3(-halfTrack, lowestY, -0.75f);
            _mainRightLocal = new Vector3(halfTrack, lowestY, -0.75f);
            if (!_hasTailWheel)
            {
                _tailWheelLocal = new Vector3(0.0f, lowestY + 0.85f, fuselageLengthM * 0.46f);
                _hasTailWheel = true;
            }
        }
    }

    private static bool TryMeasureTyreBottom(Node3D owner, Node3D gearNode, out Vector3 contactLocal)
    {
        contactLocal = Vector3.Zero;
        var meshes = new List<MeshInstance3D>();
        CollectMeshes(gearNode, meshes);
        if (meshes.Count == 0)
        {
            return false;
        }

        float minY = float.PositiveInfinity;
        var cachedVerts = new List<(Vector3[] Verts, Transform3D ToOwner)>(meshes.Count);
        foreach (MeshInstance3D mi in meshes)
        {
            if (mi.Mesh is null)
            {
                continue;
            }

            Transform3D toOwner = RelativeTransform(owner, mi);
            for (int s = 0; s < mi.Mesh.GetSurfaceCount(); s++)
            {
                Godot.Collections.Array arrays = mi.Mesh.SurfaceGetArrays(s);
                if (arrays.Count == 0)
                {
                    continue;
                }

                Vector3[] verts = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
                if (verts.Length == 0)
                {
                    continue;
                }

                cachedVerts.Add((verts, toOwner));
                for (int i = 0; i < verts.Length; i++)
                {
                    Vector3 p = toOwner * verts[i];
                    if (p.Y < minY)
                    {
                        minY = p.Y;
                    }
                }
            }
        }

        if (!float.IsFinite(minY))
        {
            return false;
        }

        // Isolate the bottom tyre contact patch (within 0.22 m of minY) so splayed struts
        // anchor directly under the rubber tyre rather than halfway up the leg.
        const float bandHeight = 0.22f;
        double sumX = 0.0;
        double sumZ = 0.0;
        int count = 0;
        foreach ((Vector3[] verts, Transform3D toOwner) in cachedVerts)
        {
            for (int i = 0; i < verts.Length; i++)
            {
                Vector3 p = toOwner * verts[i];
                if (p.Y <= minY + bandHeight)
                {
                    sumX += p.X;
                    sumZ += p.Z;
                    count++;
                }
            }
        }

        if (count == 0)
        {
            return false;
        }

        contactLocal = new Vector3((float)(sumX / count), minY, (float)(sumZ / count));
        return true;
    }

    private static void CollectMeshes(Node node, List<MeshInstance3D> output)
    {
        if (node is MeshInstance3D mi)
        {
            output.Add(mi);
        }

        foreach (Node child in node.GetChildren())
        {
            CollectMeshes(child, output);
        }
    }

    private static Transform3D RelativeTransform(Node3D ancestor, Node3D node)
    {
        Transform3D xform = Transform3D.Identity;
        Node? cursor = node;
        while (cursor is Node3D current && cursor != ancestor)
        {
            xform = current.Transform * xform;
            cursor = cursor.GetParent();
        }
        return xform;
    }

    private static Aabb ComputeSubtreeAabb(Node3D owner, Node root)
    {
        var bounds = new Aabb();
        bool any = false;
        var meshes = new List<MeshInstance3D>();
        CollectMeshes(root, meshes);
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

            Transform3D toOwner = RelativeTransform(owner, mi);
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

    private float NextFloat()
    {
        uint x = _rng;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        _rng = x;
        return (x & 0x00FFFFFFu) * (1.0f / 16777216.0f);
    }
}
