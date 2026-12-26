using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private static readonly StringName SightParamOpacity = new("opacity");
    private static readonly StringName SightParamReflector = new("reflector");
    private static readonly StringName SightParamGyroPattern = new("gyro_pattern");
    private static readonly StringName SightParamGyroLeadRad = new("gyro_lead_rad");
    private static readonly StringName SightParamWingspanStadiaRad = new("wingspan_stadia_rad");

    private const float MaxGyroLeadRad = 0.085f;
    private const float GyroLeadSmoothingTauSec = 0.08f;
    private const float DefaultWingspanMeters = 10.5f;
    private const float DefaultRangeMeters = 300.0f;
    private const float DefaultMuzzleVelocityMs = 870.0f;

    private sealed class CrewStationRig
    {
        public required string StationId;
        public Node3D? StationRoot;
        public Vector3 StationRootRestPos;
        public Node3D? TurretYaw;
        public Node3D? TurretPitch;
        public Node3D?[] BarrelRecoils = Array.Empty<Node3D?>();
        public Vector3[] BarrelRecoilRestPos = Array.Empty<Vector3>();
        public Node3D? MagazineDrum;
        public Vector3 MagazineDrumRestPos;
        public Basis MagazineDrumRestBasis = Basis.Identity;
        public Node3D? ChargingHandle;
        public Vector3 ChargingHandleRestPos;
        public Node3D? EyeTrack;
        public Node3D? EyeAds;
        public MeshInstance3D? SightCombiner;
        public ShaderMaterial? SightMaterial;
        public Node3D?[] MuzzleRefs = Array.Empty<Node3D?>();
        public Node3D?[] EjectPorts = Array.Empty<Node3D?>();
        public Vector2 SmoothedGyroLeadRad;
        public bool IsComputingGyro;
        public bool UsesBallTurretLift;
        public bool HasAppliedAngles;
    }

    private sealed class ExteriorStationNodes
    {
        public required string StationId;
        public readonly List<Node3D> TurretYaws = new();
        public readonly List<Node3D> TurretPitches = new();
        public readonly List<Node3D> HideCaps = new();
        public Node3D?[] MuzzleRefs = Array.Empty<Node3D?>();
    }

    private Node3D? _crewStationsRoot;
    private CockpitRigidView? _crewStationRigidView;
    private CockpitRigidView? _bombardierFallbackRigidView;
    private Node3D? _bombardierFallbackRoot;
    private bool _crewStationsTried;
    private string? _activeCrewStationId;
    private bool _crewStationFirstPersonActive;
    private bool _crewStationUsesSharedCockpit;
    private int _crewStationAtmoRevision = -1;

    private readonly Dictionary<string, CrewStationRig> _crewStationRigs =
        new(StringComparer.OrdinalIgnoreCase);
    private readonly List<CrewStationRig> _crewStationRigList = new();
    private readonly Dictionary<string, ExteriorStationNodes> _exteriorStationNodes =
        new(StringComparer.OrdinalIgnoreCase);
    private readonly List<ExteriorStationNodes> _exteriorStationNodeList = new();
    private readonly HashSet<Node> _protectedCrewStationExteriorNodes = new();

    private GunnerSystem? _cachedCrewGunnerSystem;
    private CrewStationRig?[] _mountStationRigs = Array.Empty<CrewStationRig?>();
    private ExteriorStationNodes?[] _mountExteriorNodes = Array.Empty<ExteriorStationNodes?>();

    private static Shader? s_crewSightGlassShader;

    /// <summary>True when <c>&lt;id&gt;_stations.glb</c> exists and loaded for this aircraft.</summary>
    public bool HasCrewStationsModel
    {
        get
        {
            EnsureCrewStationsLoaded();
            return _crewStationsRoot is not null;
        }
    }

    /// <summary>Canonical id of the currently active first-person crew station, or <see langword="null"/>.</summary>
    public string? ActiveCrewStationId => _activeCrewStationId;

    /// <summary>True while a first-person non-pilot crew station is currently active on this visual.</summary>
    public bool IsFirstPersonCrewStationActive => _crewStationFirstPersonActive;

    /// <summary>Visible root node for the currently active crew station interior, or <see langword="null"/>.</summary>
    public Node3D? ActiveCrewStationRoot =>
        _crewStationFirstPersonActive && _crewStationsRoot is { Visible: true }
            ? _crewStationsRoot
            : null;

    /// <summary>
    /// Returns <see langword="true"/> when <c>&lt;id&gt;_stations.glb</c> provides a hero 3D interior
    /// root for <paramref name="stationId"/> (e.g. <c>top</c>, <c>ball</c>, <c>bombardier</c>,
    /// <c>navigator_astrodome</c>).
    /// </summary>
    public bool HasHeroStation(string stationId)
    {
        if (string.IsNullOrWhiteSpace(stationId)) return false;
        EnsureCrewStationsLoaded();
        return _crewStationsRoot is not null
            && _crewStationRigs.TryGetValue(stationId, out CrewStationRig? rig)
            && rig.StationRoot is not null;
    }

    /// <summary>
    /// Pre-loads <c>&lt;id&gt;_stations.glb</c> hidden during spawn/loading and initializes its
    /// <see cref="CockpitRigidView"/> so the first switch to a crew station has zero load stall.
    /// </summary>
    public void PrewarmCrewStations()
    {
        _isPlayerAircraft = true;
        if (_fallbackPlane is not null || _fallbackBomber is not null) return;
        EnsureCrewStationsLoaded();
        if (_crewStationsRoot is null) return;

        _crewStationsRoot.Visible = false;
        for (int i = 0; i < _crewStationRigList.Count; i++)
        {
            if (_crewStationRigList[i].StationRoot is { } root) root.Visible = false;
        }
        if (!CockpitRigidView.DisabledForDiagnostics)
        {
            _crewStationRigidView ??= new CockpitRigidView(_crewStationsRoot);
        }
    }

    /// <summary>
    /// Activates or clears a first-person non-pilot crew station. When active with a hero station,
    /// hides the pilot cockpit, shows ONLY <c>Station_&lt;stationId&gt;_Root</c>, hides ONLY
    /// <c>ExteriorHideCap_&lt;stationId&gt;</c>, <c>ExteriorTurretYaw_&lt;stationId&gt;</c>, and
    /// <c>ExteriorTurretPitch_&lt;stationId&gt;</c> (plus dummy gunner head nodes for that station),
    /// keeps OTHER unmanned turrets and exterior wings/engines/props/tailplane/fuselage visible,
    /// and disables <c>HullLiner</c> (kept enabled ONLY for shared-pilot-cockpit observers and the ball turret).
    /// Passing <see langword="null"/> restores all exterior station nodes and hides <c>_crewStationsRoot</c>.
    /// </summary>
    public void SetActiveCrewStation(string? stationId, bool isFirstPersonStation) =>
        SetActiveCrewStation(stationId, isFirstPersonStation, usesSharedCockpit: false);

    /// <summary>
    /// Activates or clears a first-person non-pilot crew station with optional shared-pilot-cockpit
    /// support (for side-by-side observers such as Mosquito Navigator or C-47 Co-Pilot).
    /// </summary>
    public void SetActiveCrewStation(
        string? stationId,
        bool isFirstPersonStation,
        bool usesSharedCockpit)
    {
        _isPlayerAircraft = true;
        string? normalizedId = isFirstPersonStation && !string.IsNullOrWhiteSpace(stationId)
            ? stationId
            : null;
        bool active = normalizedId is not null;
        bool shared = active && usesSharedCockpit;

        if (_crewStationFirstPersonActive == active
            && _crewStationUsesSharedCockpit == shared
            && string.Equals(_activeCrewStationId, normalizedId, StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        _activeCrewStationId = normalizedId;
        _crewStationFirstPersonActive = active;
        _crewStationUsesSharedCockpit = shared;

        if (!active)
        {
            ClearActiveCrewStationState(restoreExteriorForChase: !_cockpitView);
            return;
        }

        EnsureCrewStationsLoaded();
        CrewStationRig? activeRig = null;
        bool hasHero = _crewStationsRoot is not null
            && _crewStationRigs.TryGetValue(normalizedId!, out activeRig)
            && activeRig.StationRoot is not null;

        if (shared && !hasHero)
        {
            // Observer shares the pilot's hero cockpit (e.g. Mosquito Navigator, C-47 Co-Pilot).
            if (_crewStationsRoot is not null) _crewStationsRoot.Visible = false;
            RestoreAllExteriorStationNodes();
            SetCockpitView(true, useHeroCockpit: true);
            _cockpitRigidView?.ResetHistory();
            return;
        }

        // Entering an independent crew station: hide pilot hero cockpits without destroying state.
        if (_cockpitView) SetCockpitView(false, useHeroCockpit: true);
        if (_heroCockpit is not null)
        {
            _heroCockpit.Root.Visible = false;
            if (_heroCockpit is IShowcaseHeroCockpit showcaseCockpit) showcaseCockpit.SetActive(false);
            else _heroCockpit.Root.Position = Vector3.Zero;
        }
        if (_fighterCockpit is not null)
        {
            _fighterCockpit.Root.Visible = false;
            _fighterCockpit.Root.Position = Vector3.Zero;
        }
        if (_cockpitInterior is not null) _cockpitInterior.Visible = false;

        if (hasHero
            && string.Equals(normalizedId, "bombardier", StringComparison.OrdinalIgnoreCase)
            && GetNodeOrNull<Node3D>(BombardierCameraRig.NoseFrameNodeName) is { } legacyNose)
        {
            legacyNose.Visible = false;
        }

        // Show ONLY Station_<stationId>_Root inside _crewStationsRoot.
        if (_crewStationsRoot is not null)
        {
            _crewStationsRoot.Visible = hasHero;
            for (int i = 0; i < _crewStationRigList.Count; i++)
            {
                CrewStationRig rig = _crewStationRigList[i];
                if (rig.StationRoot is not null) rig.StationRoot.Visible = hasHero && ReferenceEquals(rig, activeRig);
            }
            if (hasHero && !CockpitRigidView.DisabledForDiagnostics)
            {
                _crewStationRigidView ??= new CockpitRigidView(_crewStationsRoot);
                _crewStationRigidView.ResetHistory();
            }
        }

        // Restore every station's exterior hide-caps and articulated turret nodes first, then hide
        // ONLY the active hero station's HideCaps, ExteriorTurretYaw_<id>, and ExteriorTurretPitch_<id>
        // (keeping all OTHER unmanned turrets visible and slewing from your window).
        RestoreAllExteriorStationNodes();
        if (hasHero && _exteriorStationNodes.TryGetValue(normalizedId!, out ExteriorStationNodes? activeExt))
        {
            for (int h = 0; h < activeExt.HideCaps.Count; h++) activeExt.HideCaps[h].Visible = false;
            for (int y = 0; y < activeExt.TurretYaws.Count; y++) activeExt.TurretYaws[y].Visible = false;
            for (int p = 0; p < activeExt.TurretPitches.Count; p++) activeExt.TurretPitches[p].Visible = false;
        }

        // Keep LOD0 exterior wings/engines/props/tailplane/fuselage crisp; hide LOD1/2 and imposter.
        if (_pilotLod0 is not null) _pilotLod0.Visible = false;
        if (_pilotLod1 is not null) _pilotLod1.Visible = false;
        if (_damageDecals is not null) _damageDecals.Visible = !hasHero;
        for (int i = 0; i < _lods.Count; i++) _lods[i].Visible = false;
        if (_imposter is not null) _imposter.Visible = false;
        if (_useShowcasePropBlur)
        {
            for (int i = 0; i < _propBlurMaterials.Count; i++)
                _propBlurMaterials[i].SetShaderParameter(PropBlurCockpitView, 1.0f);
        }
        if (_fuselageCentre is not null) _fuselageCentre.Visible = true;
        // Keep HullLiner OFF inside independent hero stations, except the ball: it draws a dark inward
        // shell that would close waist windows, ventral tunnels, bombardier bays and rear greenhouses.
        bool lined = hasHero && StationNeedsHullLiner(normalizedId!);
        SetHullLiner(lined, lined ? activeRig!.StationRoot : null);
        SyncCrewStationBallTurretLift();
    }

    /// <summary>
    /// Publishes the first-person interior rigid-origin transform (<see cref="CockpitRigidView"/>)
    /// for all non-pilot crew stations (<c>Gunner</c>, <c>Bombardier</c>, <c>Observer</c>) as well as
    /// <c>Cockpit</c>, eliminating float32 tremble at kilometre-scale floating-origin coordinates.
    /// <paramref name="seat"/> must be the camera offset relative to the aircraft origin (never
    /// pre-added to world position). Zero allocations in steady state.
    /// </summary>
    public void SetCrewStationCamera(Basis look, Basis airframe, Vector3 seat)
    {
        if (CockpitRigidView.DisabledForDiagnostics)
        {
            return;
        }

        if (_crewStationFirstPersonActive && _crewStationsRoot is { Visible: true })
        {
            _crewStationRigidView ??= new CockpitRigidView(_crewStationsRoot);
            _crewStationRigidView.Update(look, airframe, seat);
            return;
        }

        if (HasActiveHeroCockpit)
        {
            SetCockpitCamera(look, airframe, seat);
            return;
        }

        // Fallback procedural bombardier pedestal (when no *_stations.glb exists yet).
        if (GetNodeOrNull<Node3D>(BombardierCameraRig.NoseFrameNodeName) is { Visible: true } noseFrame)
        {
            if (!ReferenceEquals(_bombardierFallbackRoot, noseFrame))
            {
                _bombardierFallbackRoot = noseFrame;
                _bombardierFallbackRigidView = new CockpitRigidView(noseFrame);
            }

            _bombardierFallbackRigidView?.Update(look, airframe, seat);
        }
    }

    /// <summary>
    /// Animates both interior crew-station nodes (<c>TurretYaw</c>, <c>TurretPitch</c>,
    /// <c>BarrelRecoil</c>, <c>MagazineDrum</c>, <c>ChargingHandle</c>, <c>SightCombiner</c>)
    /// and exterior articulated nodes (<c>ExteriorTurretYaw</c>, <c>ExteriorTurretPitch</c>)
    /// from live <see cref="GunnerSystem"/> angles and telemetry. Zero heap allocations.
    /// </summary>
    public void UpdateCrewStationAnimation(
        GunnerSystem? gunners,
        double dt,
        double wingspanMeters = DefaultWingspanMeters,
        double rangeMeters = DefaultRangeMeters)
    {
        SyncCrewStationBallTurretLift();
        SyncCrewStationAtmosphere();

        if (gunners is null || gunners.MountCount == 0)
        {
            return;
        }

        EnsureMountCaches(gunners);

        float fdt = (float)Math.Clamp(dt, 0.0, 0.1);
        float gyroAlpha = fdt > 1e-5f
            ? 1.0f - MathF.Exp(-fdt / GyroLeadSmoothingTauSec)
            : 1.0f;
        double effRange = double.IsFinite(rangeMeters) && rangeMeters > 20.0
            ? Math.Clamp(rangeMeters, 50.0, 1500.0)
            : DefaultRangeMeters;
        double effSpan = double.IsFinite(wingspanMeters) && wingspanMeters > 2.0
            ? Math.Clamp(wingspanMeters, 4.0, 40.0)
            : DefaultWingspanMeters;
        float stadiaRad = Mathf.Clamp((float)(0.5 * effSpan / effRange), 0.010f, 0.085f);

        int count = gunners.MountCount;
        for (int i = 0; i < count; i++)
        {
            double azDeg = gunners.MountAzimuthDeg(i);
            double elDeg = gunners.MountElevationDeg(i);
            float azRad = (float)(azDeg * DeterministicMath.DegToRad);
            float elRad = (float)(elDeg * DeterministicMath.DegToRad);
            Basis yawBasis = new(Vector3.Up, -azRad);
            Basis pitchBasis = new(Vector3.Right, elRad);

            // 1. Always animate exterior articulated turrets (keeping b24j BallTurretLift parent intact).
            ExteriorStationNodes? ext = _mountExteriorNodes[i];
            if (ext is not null)
            {
                for (int y = 0; y < ext.TurretYaws.Count; y++)
                {
                    ext.TurretYaws[y].Basis = yawBasis;
                }
                for (int p = 0; p < ext.TurretPitches.Count; p++)
                {
                    ext.TurretPitches[p].Basis = pitchBasis;
                }
            }

            // 2. Animate interior hero station rig when active/visible (or on initial pose sync).
            CrewStationRig? rig = _mountStationRigs[i];
            if (rig is null)
            {
                continue;
            }

            bool isVisible = _crewStationsRoot is { Visible: true }
                && rig.StationRoot is { Visible: true };
            if (!isVisible && rig.HasAppliedAngles)
            {
                continue;
            }

            rig.HasAppliedAngles = true;
            if (rig.TurretYaw is not null)
            {
                rig.TurretYaw.Basis = yawBasis;
            }
            if (rig.TurretPitch is not null)
            {
                rig.TurretPitch.Basis = pitchBasis;
            }

            GunMountDefinition def = gunners.MountDefinition(i);
            GunnerMountTelemetry telem = gunners.GetMountTelemetry(i);

            // Axial spring-damped recoil slide along barrel axis (+Z moves aft toward breech).
            if (rig.BarrelRecoils.Length > 0)
            {
                float strokeM = def.Gun.ProjectileMassKg >= 0.08
                    ? 0.032f
                    : (def.Gun.ProjectileMassKg >= 0.03 ? 0.025f : 0.016f);
                float recoilZ = strokeM * (float)telem.BarrelRecoil;
                for (int b = 0; b < rig.BarrelRecoils.Length; b++)
                {
                    Node3D? barrel = rig.BarrelRecoils[b];
                    if (barrel is not null)
                    {
                        Vector3 rest = rig.BarrelRecoilRestPos[b];
                        barrel.Position = new Vector3(rest.X, rest.Y, rest.Z + recoilZ);
                    }
                }
            }

            // Drum / pan magazine swap and charging-handle rack animation.
            AnimateDrumReload(rig, in telem);

            // Collimated 3D ComputingGyro (Sperry K-3 / K-4) reticle lead & wingspan stadia ring.
            if (rig.SightMaterial is { } sightMat)
            {
                bool isGyro = def.SightKind == GunSightKind.ComputingGyro || def.ComputingSight;
                if (rig.IsComputingGyro != isGyro)
                {
                    rig.IsComputingGyro = isGyro;
                    sightMat.SetShaderParameter(SightParamGyroPattern, isGyro);
                }

                if (isGyro)
                {
                    double muzzleVel = def.Gun.MuzzleVelocityMs > 100.0
                        ? def.Gun.MuzzleVelocityMs
                        : DefaultMuzzleVelocityMs;
                    double tof = effRange / muzzleVel;
                    double cosEl = DeterministicMath.Cos(elDeg * DeterministicMath.DegToRad);
                    double omegaYawRad = telem.AzimuthVelDegPerSec * DeterministicMath.DegToRad * cosEl;
                    double omegaPitchRad = telem.ElevationVelDegPerSec * DeterministicMath.DegToRad;

                    // Optical lead deflection: to lead a target slewing right (+omegaYaw), the
                    // floating reticle shifts left (-X) so placing the reticle on target aims
                    // the gun barrels ahead (+X) of the target by omega * TOF.
                    Vector2 targetLead = new(
                        -(float)(omegaYawRad * tof),
                        -(float)(omegaPitchRad * tof));
                    float mag = targetLead.Length();
                    if (mag > MaxGyroLeadRad)
                    {
                        targetLead *= MaxGyroLeadRad / mag;
                    }

                    rig.SmoothedGyroLeadRad = rig.SmoothedGyroLeadRad.Lerp(targetLead, gyroAlpha);
                    sightMat.SetShaderParameter(SightParamGyroLeadRad, rig.SmoothedGyroLeadRad);
                    sightMat.SetShaderParameter(SightParamWingspanStadiaRad, stadiaRad);
                }
            }
        }
    }

    /// <summary>
    /// Returns the live <c>EyeTrack_&lt;stationId&gt;</c> and <c>EyeAds_&lt;stationId&gt;</c> transforms
    /// in <see cref="AircraftVisual"/> local coordinates (automatically including turret articulation
    /// and <c>b24j</c> <c>BallTurretLift</c> height offset). Zero allocations.
    /// </summary>
    public bool TryGetStationEyeTransforms(
        string stationId,
        out Transform3D trackLocal,
        out Transform3D adsLocal)
    {
        if (string.IsNullOrWhiteSpace(stationId))
        {
            trackLocal = Transform3D.Identity;
            adsLocal = Transform3D.Identity;
            return false;
        }

        EnsureCrewStationsLoaded();
        if (_crewStationsRoot is null
            || !_crewStationRigs.TryGetValue(stationId, out CrewStationRig? rig)
            || rig.StationRoot is null
            || (rig.EyeTrack is null && rig.EyeAds is null))
        {
            trackLocal = Transform3D.Identity;
            adsLocal = Transform3D.Identity;
            return false;
        }

        trackLocal = rig.EyeTrack is not null
            ? TransformBelow(rig.EyeTrack, this)
            : TransformBelow(rig.EyeAds!, this);
        adsLocal = rig.EyeAds is not null
            ? TransformBelow(rig.EyeAds, this)
            : trackLocal;
        return true;
    }

    /// <summary>
    /// Returns the live world-space muzzle tip position and forward barrel direction for
    /// <paramref name="stationId"/> / <paramref name="barrelIndex"/> from articulated 3D nodes
    /// (preferring the active first-person station's <c>MuzzleRef_&lt;id&gt;_&lt;n&gt;</c> and
    /// falling back to exterior <c>ExteriorMuzzleRef_&lt;id&gt;_&lt;n&gt;</c>). Zero allocations.
    /// </summary>
    public bool TryGetStationMuzzleWorld(
        string stationId,
        int barrelIndex,
        out Vector3 muzzlePos,
        out Vector3 muzzleDir)
    {
        muzzlePos = Vector3.Zero;
        muzzleDir = Vector3.Forward;
        if (string.IsNullOrWhiteSpace(stationId) || barrelIndex < 0)
        {
            return false;
        }

        // Priority 1: Active first-person station interior MuzzleRef_<id>_<n>.
        if (_crewStationFirstPersonActive
            && _crewStationsRoot is { Visible: true }
            && string.Equals(_activeCrewStationId, stationId, StringComparison.OrdinalIgnoreCase)
            && _crewStationRigs.TryGetValue(stationId, out CrewStationRig? rig))
        {
            Node3D? muzzleNode = ResolveIndexedNode(rig.MuzzleRefs, barrelIndex);
            if (muzzleNode is not null)
            {
                Transform3D world = GlobalTransform * TransformBelow(muzzleNode, this);
                muzzlePos = world.Origin;
                muzzleDir = (-world.Basis.Z).Normalized();
                return true;
            }
        }

        // Priority 2: Articulated exterior muzzle reference (for unmanned AI turrets / chase views).
        if (_exteriorStationNodes.TryGetValue(stationId, out ExteriorStationNodes? ext))
        {
            Node3D? extMuzzle = ResolveIndexedNode(ext.MuzzleRefs, barrelIndex);
            if (extMuzzle is not null)
            {
                Transform3D world = GlobalTransform * TransformBelow(extMuzzle, this);
                muzzlePos = world.Origin;
                muzzleDir = (-world.Basis.Z).Normalized();
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Returns the world-space breech ejection port position and outward ejection basis for
    /// spent brass shell casing spawning inside a first-person gunner station. Zero allocations.
    /// </summary>
    public bool TryGetStationEjectWorld(
        string stationId,
        int barrelIndex,
        out Vector3 ejectPos,
        out Vector3 ejectDir,
        out Vector3 rightDir,
        out Vector3 upDir)
    {
        ejectPos = Vector3.Zero;
        ejectDir = Vector3.Right;
        rightDir = Vector3.Right;
        upDir = Vector3.Up;
        if (!_crewStationFirstPersonActive
            || _crewStationsRoot is not { Visible: true }
            || string.IsNullOrWhiteSpace(stationId)
            || !_crewStationRigs.TryGetValue(stationId, out CrewStationRig? rig))
        {
            return false;
        }

        Node3D? portNode = ResolveIndexedNode(rig.EjectPorts, barrelIndex);
        if (portNode is not null)
        {
            Transform3D world = GlobalTransform * TransformBelow(portNode, this);
            ejectPos = world.Origin;
            rightDir = world.Basis.X.Normalized();
            upDir = world.Basis.Y.Normalized();
            ejectDir = (rightDir * 0.72f - upDir * 0.45f + world.Basis.Z.Normalized() * 0.35f).Normalized();
            return true;
        }

        Node3D? barrelNode = ResolveIndexedNode(rig.BarrelRecoils, barrelIndex) ?? rig.TurretPitch;
        if (barrelNode is not null)
        {
            Transform3D world = GlobalTransform * TransformBelow(barrelNode, this);
            rightDir = world.Basis.X.Normalized();
            upDir = world.Basis.Y.Normalized();
            Vector3 aftDir = world.Basis.Z.Normalized();
            float sideSign = (barrelIndex & 1) == 0 ? 1.0f : -1.0f;
            ejectPos = world.Origin + aftDir * 0.12f - upDir * 0.05f + rightDir * (0.04f * sideSign);
            ejectDir = (rightDir * (0.65f * sideSign) - upDir * 0.55f + aftDir * 0.30f).Normalized();
            return true;
        }

        return false;
    }

    /// <summary>
    /// How far the <c>b24j</c> ball hangs below its modeled rest position with the gear up. The mount
    /// pivot in <c>gunners.json</c> is the lowered ball: the simulation fires from there.
    /// </summary>
    private const float BallTurretDropM = 0.33f;

    /// <summary>
    /// Returns the live vertical translation delta (m, Godot local +Y) of a retractable turret
    /// node such as <c>b24j</c>'s <c>BallTurretLift</c> relative to its mount pivot (zero when lowered).
    /// Zero allocations.
    /// </summary>
    public float GetRetractOffsetY(string? retractNodeName)
    {
        if (string.Equals(retractNodeName, "BallTurretLift", StringComparison.Ordinal))
        {
            return _liberatorMechanisms.Count == 0 ? 0.0f : GetBallTurretLiftDeltaY() + BallTurretDropM;
        }

        return 0.0f;
    }

    /// <summary>
    /// Synchronizes collimated crew-station sight shaders with <see cref="SkyAtmosphereModel"/>
    /// whenever the atmosphere revision advances. Zero allocations.
    /// </summary>
    public void SyncCrewStationAtmosphere()
    {
        int rev = SkyAtmosphereModel.CurrentRevision;
        if (_crewStationAtmoRevision == rev || _crewStationRigList.Count == 0)
        {
            return;
        }

        _crewStationAtmoRevision = rev;
        for (int i = 0; i < _crewStationRigList.Count; i++)
        {
            if (_crewStationRigList[i].SightMaterial is { } mat)
            {
                SkyAtmosphereApplier.ApplyToCanopyMaterial(mat);
            }
        }
    }

    private float GetBallTurretLiftDeltaY()
    {
        if (_aircraftId != "b24j" || _liberatorMechanisms.Count == 0)
        {
            return 0.0f;
        }

        LiberatorMechanisms mech = _liberatorMechanisms[0];
        return mech.Ball is not null ? mech.Ball.Position.Y - mech.BallRestY : 0.0f;
    }

    private void SyncCrewStationBallTurretLift()
    {
        if (_aircraftId != "b24j" || _crewStationsRoot is null || _crewStationRigList.Count == 0)
        {
            return;
        }

        float deltaY = GetBallTurretLiftDeltaY();
        for (int i = 0; i < _crewStationRigList.Count; i++)
        {
            CrewStationRig rig = _crewStationRigList[i];
            if (rig.UsesBallTurretLift && rig.StationRoot is not null)
            {
                Vector3 rest = rig.StationRootRestPos;
                rig.StationRoot.Position = new Vector3(rest.X, rest.Y + deltaY, rest.Z);
            }
        }
    }

    private void ClearActiveCrewStationState(bool restoreExteriorForChase)
    {
        _activeCrewStationId = null;
        _crewStationFirstPersonActive = false;
        _crewStationUsesSharedCockpit = false;

        if (_crewStationsRoot is not null)
        {
            _crewStationsRoot.Visible = false;
            for (int i = 0; i < _crewStationRigList.Count; i++)
            {
                if (_crewStationRigList[i].StationRoot is { } root)
                {
                    root.Visible = false;
                }
            }
        }

        RestoreAllExteriorStationNodes();
        _crewStationRigidView?.ResetHistory();

        if (restoreExteriorForChase)
        {
            if (_pilotLod0 is not null) _pilotLod0.Visible = true;
            if (_pilotLod1 is not null) _pilotLod1.Visible = true;
            if (_damageDecals is not null) _damageDecals.Visible = true;
            for (int i = 0; i < _lods.Count; i++)
            {
                _lods[i].Visible = true;
            }
            if (_imposter is not null)
            {
                _imposter.Visible = !_visibilityFxActive;
            }
            if (_useShowcasePropBlur)
            {
                for (int i = 0; i < _propBlurMaterials.Count; i++)
                {
                    _propBlurMaterials[i].SetShaderParameter(PropBlurCockpitView, 0.0f);
                }
            }
            SetHullLiner(false);
        }
    }

    private void RestoreAllExteriorStationNodes()
    {
        for (int i = 0; i < _exteriorStationNodeList.Count; i++)
        {
            ExteriorStationNodes ext = _exteriorStationNodeList[i];
            for (int h = 0; h < ext.HideCaps.Count; h++)
            {
                ext.HideCaps[h].Visible = true;
            }
            for (int y = 0; y < ext.TurretYaws.Count; y++)
            {
                ext.TurretYaws[y].Visible = true;
            }
            for (int p = 0; p < ext.TurretPitches.Count; p++)
            {
                ext.TurretPitches[p].Visible = true;
            }
        }
    }

    private void EnsureCrewStationsLoaded()
    {
        if (_crewStationsTried)
        {
            return;
        }

        _crewStationsTried = true;
        if (string.IsNullOrWhiteSpace(_aircraftId))
        {
            return;
        }

        string path = $"res://assets/aircraft/{_aircraftId}/model/{_aircraftId}_stations.glb";
        if (!ResourceLoader.Exists(path)
            || ResourceLoader.Load<PackedScene>(path) is not PackedScene packed)
        {
            return;
        }

        Node3D root = packed.Instantiate<Node3D>();
        root.Name = "CrewStationsInterior";
        root.Visible = false;
        AddChild(root);
        _crewStationsRoot = root;

        IndexCrewStationTree(root, currentStationId: null);

        // Hide all individual station roots until activated and configure SightCombiner shaders
        // BEFORE constructing CockpitRigidView so it preserves our collimated reflector shader.
        for (int i = 0; i < _crewStationRigList.Count; i++)
        {
            CrewStationRig rig = _crewStationRigList[i];
            if (rig.StationRoot is not null)
            {
                rig.StationRoot.Visible = false;
            }
            if (string.Equals(rig.StationId, "ball", StringComparison.OrdinalIgnoreCase)
                && string.Equals(_aircraftId, "b24j", StringComparison.OrdinalIgnoreCase))
            {
                rig.UsesBallTurretLift = true;
            }
            if (rig.SightCombiner is { } combiner)
            {
                ConfigureSightCombinerMaterial(rig, combiner);
            }
        }

        if (!CockpitRigidView.DisabledForDiagnostics)
        {
            _crewStationRigidView = new CockpitRigidView(root);
        }

        _cachedCrewGunnerSystem = null;
        _crewStationAtmoRevision = -1;
        SyncCrewStationAtmosphere();
    }

    private void ConfigureSightCombinerMaterial(CrewStationRig rig, MeshInstance3D combiner)
    {
        s_crewSightGlassShader ??= GD.Load<Shader>("res://assets/shaders/cockpit_glass.gdshader");
        var mat = new ShaderMaterial
        {
            Shader = s_crewSightGlassShader,
            RenderPriority = 2,
            ResourceName = $"crew_sight_{rig.StationId}",
        };
        mat.SetShaderParameter(SightParamOpacity, 0.045f);
        mat.SetShaderParameter(SightParamReflector, true);
        mat.SetShaderParameter(SightParamGyroPattern, false);
        mat.SetShaderParameter(SightParamGyroLeadRad, Vector2.Zero);
        mat.SetShaderParameter(SightParamWingspanStadiaRad, 0.030f);
        SkyAtmosphereApplier.ApplyToCanopyMaterial(mat);
        combiner.MaterialOverride = mat;
        combiner.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off;
        rig.SightMaterial = mat;
    }

    private void IndexCrewStationTree(Node node, string? currentStationId)
    {
        if (node is Node3D n3d)
        {
            string name = n3d.Name.ToString();
            if (name.StartsWith("Station_", StringComparison.Ordinal)
                && name.EndsWith("_Root", StringComparison.Ordinal)
                && name.Length > 13)
            {
                string id = name.Substring(8, name.Length - 13);
                CrewStationRig rig = GetOrCreateCrewStationRig(id);
                rig.StationRoot = n3d;
                rig.StationRootRestPos = n3d.Position;
                currentStationId = id;
            }
            else if (TryStripPrefix(name, "TurretYaw_", out string yawId)) GetOrCreateCrewStationRig(yawId).TurretYaw = n3d;
            else if (TryStripPrefix(name, "TurretPitch_", out string pitchId)) GetOrCreateCrewStationRig(pitchId).TurretPitch = n3d;
            else if (TryParseIndexedNode(name, "BarrelRecoil_", out string recoilId, out int recoilIdx))
            {
                CrewStationRig rig = GetOrCreateCrewStationRig(recoilId);
                SetIndexedNode(ref rig.BarrelRecoils, ref rig.BarrelRecoilRestPos, recoilIdx, n3d);
            }
            else if (TryStripPrefix(name, "MagazineDrum_", out string magId))
            {
                CrewStationRig rig = GetOrCreateCrewStationRig(magId);
                rig.MagazineDrum = n3d;
                rig.MagazineDrumRestPos = n3d.Position;
                rig.MagazineDrumRestBasis = n3d.Basis;
            }
            else if (TryStripPrefix(name, "ChargingHandle_", out string handleId))
            {
                CrewStationRig rig = GetOrCreateCrewStationRig(handleId);
                rig.ChargingHandle = n3d;
                rig.ChargingHandleRestPos = n3d.Position;
            }
            else if (TryStripPrefix(name, "EyeTrack_", out string trackId)) GetOrCreateCrewStationRig(trackId).EyeTrack = n3d;
            else if (TryStripPrefix(name, "EyeAds_", out string adsId)) GetOrCreateCrewStationRig(adsId).EyeAds = n3d;
            else if (TryStripPrefix(name, "SightCombiner_", out string sightId) && n3d is MeshInstance3D sightMesh)
                GetOrCreateCrewStationRig(sightId).SightCombiner = sightMesh;
            else if (TryParseIndexedNode(name, "MuzzleRef_", out string muzzleId, out int muzzleIdx))
                SetIndexedNode(ref GetOrCreateCrewStationRig(muzzleId).MuzzleRefs, muzzleIdx, n3d);
            else if (TryParseIndexedNode(name, "EjectPort_", out string ejectId, out int ejectIdx))
                SetIndexedNode(ref GetOrCreateCrewStationRig(ejectId).EjectPorts, ejectIdx, n3d);
            else if (currentStationId is not null)
            {
                if (name.Equals("EjectPort", StringComparison.Ordinal))
                    SetIndexedNode(ref GetOrCreateCrewStationRig(currentStationId).EjectPorts, 0, n3d);
                else if (name.Equals("MuzzleRef", StringComparison.Ordinal))
                    SetIndexedNode(ref GetOrCreateCrewStationRig(currentStationId).MuzzleRefs, 0, n3d);
            }
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++) IndexCrewStationTree(node.GetChild(i), currentStationId);
    }

    private void DiscoverCrewStationExteriorNodes(Node3D? root, bool clearExisting)
    {
        if (clearExisting)
        {
            _exteriorStationNodes.Clear();
            _exteriorStationNodeList.Clear();
            _protectedCrewStationExteriorNodes.Clear();
            _cachedCrewGunnerSystem = null;
        }
        if (root is not null) WalkExteriorCrewNodes(root);
    }

    private void WalkExteriorCrewNodes(Node node)
    {
        if (node is Node3D n3d)
        {
            string name = n3d.Name.ToString();
            if (TryStripPrefix(name, "ExteriorTurretYaw_", out string yawId))
            {
                GetOrCreateExteriorStationNodes(yawId).TurretYaws.Add(n3d);
                _protectedCrewStationExteriorNodes.Add(n3d);
            }
            else if (TryStripPrefix(name, "ExteriorTurretPitch_", out string pitchId))
            {
                GetOrCreateExteriorStationNodes(pitchId).TurretPitches.Add(n3d);
                _protectedCrewStationExteriorNodes.Add(n3d);
            }
            else if (TryStripPrefix(name, "ExteriorHideCap_", out string hideId))
            {
                GetOrCreateExteriorStationNodes(hideId).HideCaps.Add(n3d);
                _protectedCrewStationExteriorNodes.Add(n3d);
            }
            else if (TryParseIndexedNode(name, "ExteriorMuzzleRef_", out string muzzleId, out int muzzleIdx))
            {
                SetIndexedNode(ref GetOrCreateExteriorStationNodes(muzzleId).MuzzleRefs, muzzleIdx, n3d);
                _protectedCrewStationExteriorNodes.Add(n3d);
            }
            else if (TryMapDummyGunnerHead(name, out string headId1, out string? headId2, out string? headId3))
            {
                GetOrCreateExteriorStationNodes(headId1).HideCaps.Add(n3d);
                if (headId2 is not null) GetOrCreateExteriorStationNodes(headId2).HideCaps.Add(n3d);
                if (headId3 is not null) GetOrCreateExteriorStationNodes(headId3).HideCaps.Add(n3d);
                _protectedCrewStationExteriorNodes.Add(n3d);
            }
        }

        int childCount = node.GetChildCount();
        for (int i = 0; i < childCount; i++) WalkExteriorCrewNodes(node.GetChild(i));
    }

    private bool IsProtectedCrewStationExteriorNode(MeshInstance3D mesh)
    {
        if (_protectedCrewStationExteriorNodes.Contains(mesh))
        {
            return true;
        }

        string name = mesh.Name.ToString();
        return name.StartsWith("ExteriorTurretYaw_", StringComparison.Ordinal)
            || name.StartsWith("ExteriorTurretPitch_", StringComparison.Ordinal)
            || name.StartsWith("ExteriorHideCap_", StringComparison.Ordinal)
            || name.StartsWith("ExteriorMuzzleRef_", StringComparison.Ordinal)
            || name.EndsWith("GunnerHead", StringComparison.Ordinal);
    }

    private void EnsureMountCaches(GunnerSystem gunners)
    {
        if (ReferenceEquals(_cachedCrewGunnerSystem, gunners)
            && _mountStationRigs.Length == gunners.MountCount)
        {
            return;
        }

        _cachedCrewGunnerSystem = gunners;
        int count = gunners.MountCount;
        _mountStationRigs = new CrewStationRig?[count];
        _mountExteriorNodes = new ExteriorStationNodes?[count];

        for (int i = 0; i < count; i++)
        {
            string mountName = gunners.MountName(i);
            if (_crewStationRigs.TryGetValue(mountName, out CrewStationRig? rig))
            {
                _mountStationRigs[i] = rig;
                if (string.Equals(gunners.MountRetractNode(i), "BallTurretLift", StringComparison.Ordinal))
                {
                    rig.UsesBallTurretLift = true;
                }
            }
            if (_exteriorStationNodes.TryGetValue(mountName, out ExteriorStationNodes? ext))
            {
                _mountExteriorNodes[i] = ext;
            }
        }
    }

    private static void AnimateDrumReload(CrewStationRig rig, in GunnerMountTelemetry telem)
    {
        if (rig.MagazineDrum is { } drum)
        {
            if (telem.IsReloading)
            {
                float p = (float)Math.Clamp(telem.ReloadProgress, 0.0, 1.0);
                if (p < 0.30f)
                {
                    float t = p / 0.30f;
                    float ease = t * t * (3.0f - 2.0f * t);
                    drum.Visible = true;
                    drum.Position = rig.MagazineDrumRestPos + new Vector3(0.09f * ease, 0.13f * ease, 0.03f * ease);
                    drum.Basis = rig.MagazineDrumRestBasis * new Basis(Vector3.Forward, 0.42f * ease);
                }
                else if (p < 0.55f)
                {
                    drum.Visible = false;
                }
                else if (p < 0.82f)
                {
                    float t = (p - 0.55f) / 0.27f;
                    float ease = 1.0f - t * t * (3.0f - 2.0f * t);
                    drum.Visible = true;
                    drum.Position = rig.MagazineDrumRestPos + new Vector3(0.08f * ease, 0.13f * ease, 0.02f * ease);
                    drum.Basis = rig.MagazineDrumRestBasis * new Basis(Vector3.Forward, 0.32f * ease);
                }
                else
                {
                    drum.Visible = true;
                    drum.Position = rig.MagazineDrumRestPos;
                    drum.Basis = rig.MagazineDrumRestBasis;
                }
            }
            else
            {
                drum.Visible = telem.AmmoInMag > 0 || telem.TotalAmmoRemaining > 0;
                drum.Position = rig.MagazineDrumRestPos;
                drum.Basis = rig.MagazineDrumRestBasis;
            }
        }

        if (rig.ChargingHandle is { } handle)
        {
            if (telem.IsReloading && telem.ReloadProgress >= 0.82)
            {
                float t = (float)Math.Clamp((telem.ReloadProgress - 0.82) / 0.18, 0.0, 1.0);
                // Smooth pull aft (+Z) to 0.075 m then brisk bolt-forward snap.
                float pull = t < 0.65f ? (t / 0.65f) : (1.0f - (t - 0.65f) / 0.35f);
                handle.Position = rig.ChargingHandleRestPos + new Vector3(0.0f, 0.0f, 0.075f * pull);
            }
            else
            {
                handle.Position = rig.ChargingHandleRestPos;
            }
        }
    }

    private CrewStationRig GetOrCreateCrewStationRig(string stationId)
    {
        if (_crewStationRigs.TryGetValue(stationId, out CrewStationRig? existing))
        {
            return existing;
        }

        var created = new CrewStationRig { StationId = stationId };
        _crewStationRigs[stationId] = created;
        _crewStationRigList.Add(created);
        return created;
    }

    private ExteriorStationNodes GetOrCreateExteriorStationNodes(string stationId)
    {
        if (_exteriorStationNodes.TryGetValue(stationId, out ExteriorStationNodes? existing))
        {
            return existing;
        }

        var created = new ExteriorStationNodes { StationId = stationId };
        _exteriorStationNodes[stationId] = created;
        _exteriorStationNodeList.Add(created);
        return created;
    }

    private static bool TryStripPrefix(string name, string prefix, out string rest)
    {
        if (name.StartsWith(prefix, StringComparison.Ordinal) && name.Length > prefix.Length)
        {
            rest = name.Substring(prefix.Length);
            return true;
        }

        rest = string.Empty;
        return false;
    }

    private static bool TryParseIndexedNode(
        string name, string prefix, out string stationId, out int index)
    {
        stationId = string.Empty;
        index = 0;
        if (!TryStripPrefix(name, prefix, out string rest))
        {
            return false;
        }

        int lastSep = rest.LastIndexOf('_');
        if (lastSep > 0 && lastSep + 1 < rest.Length
            && int.TryParse(rest.AsSpan(lastSep + 1), out int parsed) && parsed >= 0 && parsed < 8)
        {
            stationId = rest.Substring(0, lastSep);
            index = parsed;
            return true;
        }

        stationId = rest;
        index = 0;
        return true;
    }

    private static void SetIndexedNode(ref Node3D?[] nodes, int index, Node3D node)
    {
        if ((uint)index >= 8u) return;
        if (nodes.Length <= index) Array.Resize(ref nodes, index + 1);
        nodes[index] = node;
    }

    private static void SetIndexedNode(ref Node3D?[] nodes, ref Vector3[] restPositions, int index, Node3D node)
    {
        if ((uint)index >= 8u) return;
        if (nodes.Length <= index)
        {
            Array.Resize(ref nodes, index + 1);
            Array.Resize(ref restPositions, index + 1);
        }
        nodes[index] = node;
        restPositions[index] = node.Position;
    }

    private static Node3D? ResolveIndexedNode(Node3D?[] nodes, int index)
    {
        if (nodes.Length == 0) return null;
        if ((uint)index < (uint)nodes.Length && nodes[index] is not null) return nodes[index];
        return index == 0 ? nodes[0] : null;
    }

    private static bool TryMapDummyGunnerHead(string nodeName, out string id1, out string? id2, out string? id3)
    {
        id2 = null;
        id3 = null;
        if (TryStripPrefix(nodeName, "GunnerHead_", out id1)) return true;
        (id1, id2, id3) = nodeName switch
        {
            "NoseGunnerHead" => ("nose", (string?)null, (string?)null),
            "ChinGunnerHead" => ("chin", null, null),
            "DorsalGunnerHead" => ("dorsal", "top", "mid_upper"),
            "TopGunnerHead" => ("top", "dorsal", null),
            "MidUpperGunnerHead" => ("mid_upper", null, null),
            "BallGunnerHead" => ("ball", "ventral", null),
            "VentralGunnerHead" => ("ventral", null, null),
            "TailGunnerHead" => ("tail", null, null),
            "RearGunnerHead" => ("rear", null, null),
            "RadioGunnerHead" => ("radio", null, null),
            "WaistLGunnerHead" => ("waist_l", null, null),
            "WaistRGunnerHead" => ("waist_r", null, null),
            _ => (string.Empty, null, null),
        };
        return id1.Length > 0;
    }
}
