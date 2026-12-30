using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Combat;

/// <summary>
/// Unified AAA curving ballistic tracer (<c>&lt;= 256</c>, <c>tracer_streak.gdshader</c> parity),
/// daylight-visible ground muzzle flash (<c>&lt;= 64</c>, <c>spitfire_muzzle_flash.gdshader</c> parity),
/// and remote multiplayer searchlight beam tracker (Spec 0164 / ADR-0069 / ADR-0045).
///
/// <para>Supports both singleplayer direct projectile snapshots from <see cref="AaaBatteryModel"/>
/// and multiplayer client-extrapolated ballistic trajectories spawned from <c>24 B</c>
/// <c>TypeAaaBallisticEvent = 58</c> packets with strictly <c>0 B/frame</c> heap allocations and
/// zero GPU cost when idle.</para>
/// </summary>
public sealed partial class AaaBallisticVisuals : Node3D
{
    public const int MaxActiveTracers = 256;
    public const int MaxMuzzleFlashes = 64;
    public const int MaxRemoteSearchlights = 16;

    private static readonly StringName NightFactorParam = "night_factor";
    private static readonly StringName SlipstreamShearParam = "slipstream_shear";

    // Authentic linear pyrotechnic chromaticities matching ADR-0045 / Spec 0093.
    private static readonly Color AxisYellowWhite = new(1.00f, 0.88f, 0.42f, 1.0f);
    private static readonly Color AxisGreenWhite = new(0.76f, 0.96f, 0.56f, 1.0f);
    private static readonly Color AlliedRedTracer = new(1.00f, 0.22f, 0.10f, 1.0f);
    private static readonly Color AlliedAmberTracer = new(1.00f, 0.56f, 0.16f, 1.0f);

    private struct MuzzleFlashSlot
    {
        public bool Active;
        public double EastM;
        public double NorthM;
        public double AltitudeM;
        public Vector3 DirEnu;
        public float AgeSec;
        public float DurationSec;
        public float LengthM;
        public float WidthM;
        public float CalNorm;
        public float Phase01;
    }

    private struct RemoteTracerSlot
    {
        public bool Active;
        public Vec3 Position;
        public Vec3 Velocity;
        public double DragCoeff;
        public float AgeSec;
        public float BurnSec;
        public float CaliberMm;
        public AaaFaction Faction;
        public float Phase01;
    }

    private struct RemoteSearchlightSlot
    {
        public bool Active;
        public ushort SiteId;
        public byte UnitIndex;
        public Vec3 BasePosition;
        public Vec3 AimDirection;
        public bool Locked;
        public float StaleSec;
        public uint Seed;
    }

    private readonly MuzzleFlashSlot[] _flashes = new MuzzleFlashSlot[MaxMuzzleFlashes];
    private readonly RemoteTracerSlot[] _remoteTracers = new RemoteTracerSlot[MaxActiveTracers];
    private readonly RemoteSearchlightSlot[] _remoteSearchlights = new RemoteSearchlightSlot[MaxRemoteSearchlights];
    private readonly float[] _tracerBuf = new float[MaxActiveTracers * MultiMeshBulkUpload.StrideTransformColorCustom];
    private readonly float[] _flashBuf = new float[MaxMuzzleFlashes * MultiMeshBulkUpload.StrideTransformCustom];

    private int _flashCursor;
    private int _activeFlashCount;
    private int _remoteTracerCursor;
    private int _activeRemoteTracerCount;

    private RenderOrigin? _origin;
    private ShaderMaterial? _tracerMat;
    private MultiMesh? _tracerMm;
    private Rid _tracerMmRid;
    private MultiMeshInstance3D? _tracerNode;
    private int _lastVisibleTracers;

    private ShaderMaterial? _flashMat;
    private MultiMesh? _flashMm;
    private Rid _flashMmRid;
    private MultiMeshInstance3D? _flashNode;
    private int _lastVisibleFlashes;
    private float _lastFlashNightFactor = float.NaN;
    private int _prewarmFramesLeft;

    internal GlobeRender? Globe { get; set; }

    public int VisibleTracerCount { get; private set; }
    public int VisibleMuzzleFlashCount { get; private set; }

    public override void _Ready()
    {
        SetProcess(false);
        EnsureResources();
        if (!string.Equals(DisplayServer.GetName(), "headless", StringComparison.OrdinalIgnoreCase))
        {
            ArmPipelinePrewarm();
        }
    }

    public void SetRenderOrigin(RenderOrigin? origin)
    {
        _origin = origin;
        if (origin is not null && IsInsideTree())
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }
    }

    public void ResetAll()
    {
        Array.Clear(_flashes);
        Array.Clear(_remoteTracers);
        Array.Clear(_remoteSearchlights);
        _flashCursor = 0;
        _activeFlashCount = 0;
        _remoteTracerCursor = 0;
        _activeRemoteTracerCount = 0;
        VisibleTracerCount = 0;
        VisibleMuzzleFlashCount = 0;
        HideNodes();
    }

    /// <summary>Spawns a brief daylight-visible ground/ship muzzle flash (0.08–0.18 s, 0 B alloc).</summary>
    public void SpawnMuzzleFlash(
        Vec3 muzzlePosEnu,
        Vec3 launchVelocityEnu,
        byte caliberCode,
        byte seed)
    {
        if (!double.IsFinite(muzzlePosEnu.X) || !double.IsFinite(muzzlePosEnu.Y) || !double.IsFinite(muzzlePosEnu.Z))
        {
            return;
        }

        Vec3 dir = launchVelocityEnu.LengthSquared > 1.0
            ? launchVelocityEnu.NormalizedOrZero()
            : new Vec3(0.0, 0.0, 1.0);

        bool isHeavy = (caliberCode & 0x03) >= 2;
        bool isSuperHeavy = (caliberCode & 0x03) >= 3;
        bool isMedium = (caliberCode & 0x03) == 1;

        float dur = isSuperHeavy ? 0.18f : isHeavy ? 0.15f : isMedium ? 0.10f : 0.08f;
        float len = isSuperHeavy ? 6.2f : isHeavy ? 4.8f : isMedium ? 2.1f : 1.25f;
        float width = isSuperHeavy ? 3.4f : isHeavy ? 2.6f : isMedium ? 1.15f : 0.72f;
        float calNorm = isHeavy ? 1.0f : isMedium ? 0.80f : 0.45f;
        float phase01 = ((seed * 53u + 11u) & 0xFFu) * (1.0f / 255.0f);

        int slot = _flashCursor;
        _flashCursor = (_flashCursor + 1) & (MaxMuzzleFlashes - 1);
        if (!_flashes[slot].Active)
        {
            _activeFlashCount++;
        }

        _flashes[slot] = new MuzzleFlashSlot
        {
            Active = true,
            EastM = muzzlePosEnu.X,
            NorthM = muzzlePosEnu.Y,
            AltitudeM = muzzlePosEnu.Z,
            DirEnu = new Vector3((float)dir.X, (float)dir.Y, (float)dir.Z),
            AgeSec = 0.0f,
            DurationSec = dur,
            LengthM = len,
            WidthM = width,
            CalNorm = calNorm,
            Phase01 = phase01,
        };
    }

    /// <summary>
    /// Spawns a client-extrapolated curving ballistic light/medium AA tracer from a multiplayer
    /// <c>TypeAaaBallisticEvent = 58</c> launch packet (0 B alloc).
    /// </summary>
    public void SpawnClientTracer(
        Vec3 muzzlePosEnu,
        Vec3 launchVelocityEnu,
        AaaFaction faction,
        byte caliberCode,
        byte seed)
    {
        if (launchVelocityEnu.LengthSquared < 100.0)
        {
            return;
        }

        double calMm = AaaFireRecord.DecodeCaliberMm(caliberCode);
        bool isMedium = (caliberCode & 0x03) == 1;
        double dragCoeff = isMedium ? 0.00018 : 0.00048;
        float burnSec = isMedium ? 6.5f : 4.2f;
        float phase01 = ((seed * 89u + 7u) & 0xFFu) * (1.0f / 255.0f);

        int slot = _remoteTracerCursor;
        _remoteTracerCursor = (_remoteTracerCursor + 1) & (MaxActiveTracers - 1);
        if (!_remoteTracers[slot].Active)
        {
            _activeRemoteTracerCount++;
        }

        _remoteTracers[slot] = new RemoteTracerSlot
        {
            Active = true,
            Position = muzzlePosEnu,
            Velocity = launchVelocityEnu,
            DragCoeff = dragCoeff,
            AgeSec = 0.0f,
            BurnSec = burnSec,
            CaliberMm = (float)calMm,
            Faction = faction,
            Phase01 = phase01,
        };
    }

    /// <summary>Records or refreshes a multiplayer searchlight beam update (0 B alloc).</summary>
    public void UpsertRemoteSearchlight(
        ushort siteId,
        byte unitIndex,
        Vec3 basePosEnu,
        Vec3 aimVectorEnu,
        bool locked,
        byte seed)
    {
        Vec3 dir = aimVectorEnu.NormalizedOrZero();
        if (dir.LengthSquared < 0.25)
        {
            return;
        }

        int freeSlot = -1;
        int stalestSlot = 0;
        float maxStale = -1.0f;
        for (int i = 0; i < MaxRemoteSearchlights; i++)
        {
            ref RemoteSearchlightSlot s = ref _remoteSearchlights[i];
            if (s.Active && s.SiteId == siteId && s.UnitIndex == unitIndex)
            {
                s.BasePosition = basePosEnu;
                s.AimDirection = dir;
                s.Locked = locked;
                s.StaleSec = 0.0f;
                return;
            }
            if (!s.Active && freeSlot < 0)
            {
                freeSlot = i;
            }
            if (s.StaleSec > maxStale)
            {
                maxStale = s.StaleSec;
                stalestSlot = i;
            }
        }

        int chosen = freeSlot >= 0 ? freeSlot : stalestSlot;
        _remoteSearchlights[chosen] = new RemoteSearchlightSlot
        {
            Active = true,
            SiteId = siteId,
            UnitIndex = unitIndex,
            BasePosition = basePosEnu,
            AimDirection = dir,
            Locked = locked,
            StaleSec = 0.0f,
            Seed = unchecked((uint)siteId * 0x9E37_79B9u ^ (uint)(unitIndex + 1) * 0x85EB_CA6Bu ^ seed),
        };
    }

    /// <summary>Advances remote searchlight expiration timers and copies active beams for <see cref="FlakAndSearchlightFx"/>.</summary>
    public int StepAndCopyRemoteSearchlights(
        double delta,
        Span<FlakAndSearchlightFx.ExternalSearchlightBeam> destination)
    {
        float dt = (float)Math.Clamp(delta, 0.0, 0.2);
        int written = 0;
        for (int i = 0; i < MaxRemoteSearchlights; i++)
        {
            ref RemoteSearchlightSlot s = ref _remoteSearchlights[i];
            if (!s.Active) continue;
            s.StaleSec += dt;
            if (s.StaleSec > 2.5f)
            {
                s.Active = false;
                continue;
            }

            if (written < destination.Length)
            {
                destination[written++] = new FlakAndSearchlightFx.ExternalSearchlightBeam(
                    s.BasePosition.X,
                    s.BasePosition.Y,
                    s.BasePosition.Z,
                    (float)s.AimDirection.X,
                    (float)s.AimDirection.Y,
                    (float)s.AimDirection.Z,
                    s.Locked,
                    s.Seed);
            }
        }

        return written;
    }

    /// <summary>Updates curving tracers (from live SP <paramref name="aaaModel"/> and/or MP extrapolated pool) + muzzle flashes.</summary>
    public void UpdateFx(double delta, AaaBatteryModel? aaaModel, double subStepExtrapolationSec = 0.0)
    {
        bool hasLiveProj = aaaModel is not null && aaaModel.ActiveProjectileCount > 0;
        if (!hasLiveProj && _activeRemoteTracerCount <= 0 && _activeFlashCount <= 0)
        {
            if (_prewarmFramesLeft > 0)
            {
                _prewarmFramesLeft--;
                if (_prewarmFramesLeft == 0)
                {
                    HideNodes();
                }
                return;
            }
            if (VisibleTracerCount != 0 || VisibleMuzzleFlashCount != 0
                || _lastVisibleTracers != 0 || _lastVisibleFlashes != 0)
            {
                VisibleTracerCount = 0;
                VisibleMuzzleFlashCount = 0;
                HideNodes();
            }
            return;
        }

        _prewarmFramesLeft = 0;
        EnsureResources();
        if (_origin is not null && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        float dt = (float)Math.Clamp(delta, 0.0, 0.1);
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;
        float nightFactor = FlakAndSearchlightModel.ComputeSearchlightFactor(SkyAtmosphereModel.Current.SunElevationDegrees);
        float hdrMult = Mathf.Lerp(1.85f, 3.10f, nightFactor);

        UpdateMuzzleFlashes(dt, originE, originN, globeAnchor, nightFactor);
        UpdateTracers(dt, aaaModel, subStepExtrapolationSec, originE, originN, globeAnchor, hdrMult);
    }

    private void UpdateMuzzleFlashes(
        float dt,
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor,
        float nightFactor)
    {
        if (_flashMm is null || _flashNode is null || _flashMat is null)
        {
            return;
        }

        if (_activeFlashCount <= 0)
        {
            VisibleMuzzleFlashCount = 0;
            MultiMeshBulkUpload.Commit(_flashMmRid, _flashNode, _flashBuf, 0, ref _lastVisibleFlashes);
            return;
        }

        if (float.IsNaN(_lastFlashNightFactor) || MathF.Abs(nightFactor - _lastFlashNightFactor) > 0.005f)
        {
            _lastFlashNightFactor = nightFactor;
            _flashMat.SetShaderParameter(NightFactorParam, nightFactor);
        }

        int written = 0;
        int alive = 0;
        for (int i = 0; i < MaxMuzzleFlashes; i++)
        {
            ref MuzzleFlashSlot f = ref _flashes[i];
            if (!f.Active) continue;

            f.AgeSec += dt;
            if (f.AgeSec >= f.DurationSec)
            {
                f.Active = false;
                continue;
            }
            alive++;

            float u = f.AgeSec / f.DurationSec;
            // Sharp convex daylight-visible flash peaking at launch and snapping cleanly out.
            float intensity = MathF.Pow(1.0f - u, 1.85f) * Mathf.Lerp(0.88f, 1.0f, nightFactor);

            ComputeFrame(
                f.EastM, f.NorthM, f.AltitudeM,
                originE, originN, globeAnchor,
                out Vector3 pos, out Vector3 eastAxis, out Vector3 northAxis, out Vector3 upAxis);

            Vector3 boreDir = (eastAxis * f.DirEnu.X + northAxis * f.DirEnu.Y + upAxis * f.DirEnu.Z).Normalized();
            if (boreDir.LengthSquared() < 0.25f) boreDir = upAxis;
            Vector3 refAxis = MathF.Abs(boreDir.Y) < 0.92f ? Vector3.Up : Vector3.Right;
            Vector3 right = boreDir.Cross(refAxis).Normalized();
            Vector3 up = right.Cross(boreDir).Normalized();

            // Spitfire muzzle flash mesh points along -Z, so Z basis = -boreDir.
            float scalePulse = 0.85f + 0.30f * (1.0f - u);
            var basis = new Basis(
                right * (f.WidthM * scalePulse),
                up * (f.WidthM * scalePulse),
                -boreDir * (f.LengthM * scalePulse));

            var tf = new Transform3D(basis, pos);
            MultiMeshBulkUpload.WriteTransformCustom(
                _flashBuf, written++, in tf, new Color(intensity, f.CalNorm, f.Phase01, 0.0f));
        }

        _activeFlashCount = alive;
        VisibleMuzzleFlashCount = written;
        MultiMeshBulkUpload.Commit(_flashMmRid, _flashNode, _flashBuf, written, ref _lastVisibleFlashes);
    }

    private void UpdateTracers(
        float dt,
        AaaBatteryModel? aaaModel,
        double subStepExtrapolationSec,
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor,
        float hdrMult)
    {
        if (_tracerMm is null || _tracerNode is null)
        {
            return;
        }

        int written = 0;

        // 1. Live singleplayer curving 3-DOF projectiles directly from AaaBatteryModel.
        if (aaaModel is not null && aaaModel.ActiveProjectileCount > 0)
        {
            int slots = aaaModel.ProjectileSlotCount;
            double extrap = Math.Clamp(subStepExtrapolationSec, 0.0, 0.12);
            for (int s = 0; s < slots && written < MaxActiveTracers; s++)
            {
                if (!aaaModel.TryGetActiveProjectile(s, out AaaProjectileSnapshot snap))
                {
                    continue;
                }

                if (snap.TracerBurnSec <= 0.0 || snap.AgeSec > snap.TracerBurnSec)
                {
                    continue;
                }

                double speed = snap.Velocity.Length;
                if (speed < 40.0)
                {
                    continue;
                }

                Vec3 headEnu = snap.Position + snap.Velocity * extrap
                    + new Vec3(0.0, 0.0, -0.5 * 9.80665 * extrap * extrap);
                double streakTime = snap.CaliberMm >= 35.0 ? 0.042 : 0.032;
                double streakLen = Math.Clamp(speed * streakTime, 8.0, 38.0);
                Vec3 dirEnu = snap.Velocity / speed;
                Vec3 tailEnu = headEnu - dirEnu * streakLen;

                float env = ComputeBurnEnvelope((float)snap.AgeSec, (float)snap.TracerBurnSec);
                if (WriteTracerInstance(
                        written,
                        headEnu,
                        tailEnu,
                        snap.Faction,
                        (float)snap.CaliberMm,
                        env,
                        hdrMult,
                        phase: ((s * 37) & 0xFF) * (1.0f / 255.0f),
                        originE,
                        originN,
                        globeAnchor))
                {
                    written++;
                }
            }
        }

        // 2. Multiplayer client-extrapolated curving ballistic tracers.
        if (_activeRemoteTracerCount > 0)
        {
            int alive = 0;
            for (int i = 0; i < MaxActiveTracers; i++)
            {
                ref RemoteTracerSlot tr = ref _remoteTracers[i];
                if (!tr.Active) continue;

                tr.AgeSec += dt;
                if (tr.AgeSec >= tr.BurnSec || tr.Position.Z < -50.0)
                {
                    tr.Active = false;
                    continue;
                }

                // Gravity + quadratic drag produces true arching ballistic curve on MP clients.
                double vLen = tr.Velocity.Length;
                if (vLen < 35.0)
                {
                    tr.Active = false;
                    continue;
                }

                double drag = tr.DragCoeff * vLen;
                Vec3 acc = new(-tr.Velocity.X * drag, -tr.Velocity.Y * drag, -9.80665 - tr.Velocity.Z * drag);
                tr.Position += tr.Velocity * dt + acc * (0.5 * dt * dt);
                tr.Velocity += acc * dt;
                alive++;

                if (written < MaxActiveTracers)
                {
                    double speed = tr.Velocity.Length;
                    double streakTime = tr.CaliberMm >= 35.0 ? 0.042 : 0.032;
                    double streakLen = Math.Clamp(speed * streakTime, 8.0, 38.0);
                    Vec3 tailEnu = tr.Position - (tr.Velocity / Math.Max(speed, 1.0)) * streakLen;
                    float env = ComputeBurnEnvelope(tr.AgeSec, tr.BurnSec);
                    if (WriteTracerInstance(
                            written,
                            tr.Position,
                            tailEnu,
                            tr.Faction,
                            tr.CaliberMm,
                            env,
                            hdrMult,
                            tr.Phase01,
                            originE,
                            originN,
                            globeAnchor))
                    {
                        written++;
                    }
                }
            }
            _activeRemoteTracerCount = alive;
        }

        VisibleTracerCount = written;
        MultiMeshBulkUpload.Commit(_tracerMmRid, _tracerNode, _tracerBuf, written, ref _lastVisibleTracers);
    }

    private bool WriteTracerInstance(
        int slot,
        Vec3 headEnu,
        Vec3 tailEnu,
        AaaFaction faction,
        float caliberMm,
        float envelope,
        float hdrMult,
        float phase,
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor)
    {
        Vector3 head = ComputePoint(headEnu.X, headEnu.Y, headEnu.Z, originE, originN, globeAnchor);
        Vector3 tail = ComputePoint(tailEnu.X, tailEnu.Y, tailEnu.Z, originE, originN, globeAnchor);
        Vector3 seg = tail - head;
        float len = seg.Length();
        if (len < 0.05f)
        {
            return false;
        }

        Vector3 z = seg / len;
        Vector3 helper = MathF.Abs(z.Y) < 0.9f ? Vector3.Up : Vector3.Right;
        Vector3 x = z.Cross(helper).Normalized();
        Vector3 y = z.Cross(x);

        // Caliber-proportional core width & px_min matching Spec 0093 / ADR-0045.
        float worldWidth = caliberMm >= 35.0f ? 0.14f : caliberMm >= 18.0f ? 0.095f : 0.065f;
        float pxMin = caliberMm >= 35.0f ? 2.15f : caliberMm >= 18.0f ? 1.55f : 1.15f;
        float haloMult = caliberMm >= 35.0f ? 1.85f : 1.35f;

        Color col = ResolveTracerColor(faction, caliberMm, phase);
        col.A = envelope;

        var basis = new Basis(x * worldWidth, y * worldWidth, z * len);
        var tf = new Transform3D(basis, (head + tail) * 0.5f);
        MultiMeshBulkUpload.WriteTransformColorCustom(
            _tracerBuf, slot, in tf, col, new Color(pxMin, hdrMult, haloMult, phase));
        return true;
    }

    private static Color ResolveTracerColor(AaaFaction faction, float caliberMm, float phase)
    {
        if (faction == AaaFaction.Axis)
        {
            // Luftwaffe/Wehrmacht 2 cm / 3.7 cm: yellow-white or pale green-white pyrotechnic trace.
            return phase > 0.65f ? AxisGreenWhite : AxisYellowWhite;
        }

        // Allied 40 mm Bofors / 20 mm Oerlikon / .50 cal: vivid red or warm orange-red.
        return caliberMm >= 35.0f ? AlliedAmberTracer : AlliedRedTracer;
    }

    private static float ComputeBurnEnvelope(float ageSec, float burnSec)
    {
        if (burnSec <= 0.05f) return 0.0f;
        float ignite = Math.Clamp(ageSec / 0.03f, 0.25f, 1.0f);
        float burnoutStart = burnSec * 0.82f;
        float burnout = ageSec <= burnoutStart
            ? 1.0f
            : Math.Clamp(1.0f - (ageSec - burnoutStart) / MathF.Max(0.05f, burnSec - burnoutStart), 0.0f, 1.0f);
        return ignite * burnout;
    }

    private Vector3 ComputePoint(
        double eastM,
        double northM,
        double altitudeM,
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor)
    {
        if (Globe is { } globe && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            return SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altitudeM));
        }

        return new Vector3((float)(eastM - originE), (float)altitudeM, (float)-(northM - originN));
    }

    private void ComputeFrame(
        double eastM,
        double northM,
        double altitudeM,
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor,
        out Vector3 pos,
        out Vector3 eastAxis,
        out Vector3 northAxis,
        out Vector3 upAxis)
    {
        if (Globe is { } globe && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            pos = SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altitudeM));
            eastAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.East));
            northAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.North));
            upAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.Up));
            return;
        }

        pos = new Vector3((float)(eastM - originE), (float)altitudeM, (float)-(northM - originN));
        eastAxis = Vector3.Right;
        northAxis = Vector3.Forward;
        upAxis = Vector3.Up;
    }

    private void HideNodes()
    {
        if (_prewarmFramesLeft > 0) return;
        if (_tracerMm is not null)
        {
            MultiMeshBulkUpload.Commit(_tracerMmRid, _tracerNode, _tracerBuf, 0, ref _lastVisibleTracers);
        }
        if (_flashMm is not null)
        {
            MultiMeshBulkUpload.Commit(_flashMmRid, _flashNode, _flashBuf, 0, ref _lastVisibleFlashes);
        }
    }

    private void EnsureResources()
    {
        if (_tracerNode is not null)
        {
            return;
        }

        var bounds = new Aabb(new Vector3(-35_000f, -2_000f, -35_000f), new Vector3(70_000f, 20_000f, 70_000f));

        Shader? tracerShader = ResourceLoader.Load<Shader>("res://assets/shaders/tracer_streak.gdshader");
        _tracerMat = new ShaderMaterial
        {
            Shader = tracerShader,
            RenderPriority = 2,
        };
        _tracerMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = MaxActiveTracers,
            VisibleInstanceCount = 0,
            Mesh = BuildSingleRibbonTracerMesh(),
            CustomAabb = bounds,
        };
        _tracerMmRid = _tracerMm.GetRid();
        _tracerNode = new MultiMeshInstance3D
        {
            Name = "AaaBallisticTracers",
            Multimesh = _tracerMm,
            MaterialOverride = _tracerMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_tracerNode);

        Shader? flashShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_muzzle_flash.gdshader");
        _flashMat = new ShaderMaterial
        {
            Shader = flashShader,
            RenderPriority = 3,
        };
        _flashMat.SetShaderParameter(SlipstreamShearParam, 0.0f);
        _flashMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            InstanceCount = MaxMuzzleFlashes,
            VisibleInstanceCount = 0,
            Mesh = SpitfireCombatFx.BuildMuzzleFlashUnitMesh(),
            CustomAabb = bounds,
        };
        _flashMmRid = _flashMm.GetRid();
        _flashNode = new MultiMeshInstance3D
        {
            Name = "AaaMuzzleFlashes",
            Multimesh = _flashMm,
            MaterialOverride = _flashMat,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_flashNode);
    }

    private void ArmPipelinePrewarm()
    {
        if (_tracerMm is null || _flashMm is null) return;
        // Render 1 zero-alpha microscopic instance per shader for 2 startup frames so Vulkan
        // compiles tracer_streak and spitfire_muzzle_flash PSOs during handoff, not mid-flight.
        var tf = new Transform3D(Basis.FromScale(new Vector3(0.001f, 0.001f, 0.001f)), new Vector3(0f, -5000f, 0f));
        MultiMeshBulkUpload.WriteTransformColorCustom(_tracerBuf, 0, in tf, new Color(1f, 1f, 1f, 0f), new Color(1f, 1f, 1f, 0f));
        MultiMeshBulkUpload.Commit(_tracerMmRid, _tracerNode, _tracerBuf, 1, ref _lastVisibleTracers);

        MultiMeshBulkUpload.WriteTransformCustom(_flashBuf, 0, in tf, new Color(0f, 0.5f, 0f, 0f));
        MultiMeshBulkUpload.Commit(_flashMmRid, _flashNode, _flashBuf, 1, ref _lastVisibleFlashes);
        _prewarmFramesLeft = 2;
    }

    private static ArrayMesh BuildSingleRibbonTracerMesh()
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        void Emit(Vector3 v, Vector2 uv)
        {
            st.SetNormal(Vector3.Up);
            st.SetUV(uv);
            st.AddVertex(v);
        }

        Vector3 a = new(-0.5f, 0.0f, -0.5f);
        Vector3 b = new(0.5f, 0.0f, -0.5f);
        Vector3 c = new(0.5f, 0.0f, 0.5f);
        Vector3 d = new(-0.5f, 0.0f, 0.5f);

        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(b, new Vector2(0.0f, 1.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(a, new Vector2(0.0f, 0.0f));
        Emit(c, new Vector2(1.0f, 1.0f));
        Emit(d, new Vector2(1.0f, 0.0f));

        return st.Commit();
    }
}
