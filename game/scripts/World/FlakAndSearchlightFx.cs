using System;
using Godot;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Batched, visual-only 1944 atmospheric AA flak barrage and night air-raid searchlight cone
/// renderer seated on <see cref="RenderOrigin"/> (flat UTM Zone 30N and round-Earth
/// <c>--globe</c> WGS84 ENU tangent frame).
///
/// <para>Uses at most three pooled <see cref="MultiMeshInstance3D"/> nodes (flak puffs,
/// volumetric searchlight cones, pin-point ground projector orbs) with zero per-frame heap
/// allocations and strict zero-cost hiding when inactive or at midday
/// (<c>sunElevationDeg &gt;= +3°</c>).</para>
/// </summary>
public sealed partial class FlakAndSearchlightFx : Node3D
{
    public const int MaxFlakAnchors = 12;

    private const int ConeRadialSegments = 32;
    private const int ConeRings = 16;
    private const float ConeBaseRadiusNorm = 0.007f;
    private const double MinDryLandAltitudeM = 1.2;

    private static readonly StringName SunDirParam = "sun_dir";
    private static readonly StringName SunColorParam = "sun_color";
    private static readonly StringName SunEnergyParam = "sun_energy";
    private static readonly StringName SkyHorizonParam = "sky_horizon";
    private static readonly StringName SkyTopParam = "sky_top";

    private static readonly StringName BeamTimeParam = "beam_time";
    private static readonly StringName NightFactorParam = "night_factor";
    private static readonly StringName FlareTimeParam = "flare_time";
    private static readonly StringName DistanceScaleGainParam = "distance_scale_gain";
    private static readonly StringName MaxDistanceBoostParam = "max_distance_boost_m";
    private static readonly StringName DistanceAttenuationParam = "distance_attenuation";
    private static readonly StringName DirectionalForwardParam = "directional_forward";

    private static readonly Color BeamTintCool = new(0.76f, 0.88f, 1.00f, 1.0f);
    private static readonly Color BeamTintWarm = new(0.84f, 0.91f, 0.98f, 1.0f);
    private static readonly Color ProjectorLampColor = new(0.92f, 0.96f, 1.00f, 1.0f);

    private struct SiteFrameCache
    {
        public Vector3 BasePos;
        public Vector3 EastAxis;
        public Vector3 NorthAxis;
        public Vector3 UpAxis;
        public double CachedOriginEast;
        public double CachedOriginNorth;
        public long CachedEpoch;
        public bool Valid;
    }

    private struct SearchlightCandidate
    {
        public FlakAndSearchlightModel.SearchlightAnchor Anchor;
        public double DistSq;
        public bool Preferred;
    }

    /// <summary>Live searchlight projector beam driven by <see cref="IronSkies.FlightModel.Combat.AaaBatteryModel"/> or MP replication (Spec 0164).</summary>
    public readonly record struct ExternalSearchlightBeam(
        double BaseEastM,
        double BaseNorthM,
        double BaseAltitudeM,
        float DirEast,
        float DirNorth,
        float DirUp,
        bool Locked,
        uint Seed);

    private readonly FlakAndSearchlightModel.FlakAnchor[] _flakAnchors = new FlakAndSearchlightModel.FlakAnchor[MaxFlakAnchors];
    private readonly FlakAndSearchlightModel.FlakBurstSample[] _flakSamples =
        new FlakAndSearchlightModel.FlakBurstSample[FlakAndSearchlightModel.MaxActiveFlakPuffs];
    private readonly FlakAndSearchlightModel.SearchlightAnchor[] _searchlightAnchors =
        new FlakAndSearchlightModel.SearchlightAnchor[FlakAndSearchlightModel.MaxActiveSearchlights];
    private readonly SiteFrameCache[] _searchlightFrames =
        new SiteFrameCache[FlakAndSearchlightModel.MaxActiveSearchlights];
    private readonly SearchlightCandidate[] _candidateScratch = new SearchlightCandidate[25];
    private readonly ExternalSearchlightBeam[] _externalBeams =
        new ExternalSearchlightBeam[FlakAndSearchlightModel.MaxActiveSearchlights];
    private int _externalBeamCount;
    private bool _useExternalSearchlights;

    private int _flakAnchorCount;
    private int _searchlightAnchorCount;
    private int _cachedFocusCellX = int.MinValue;
    private int _cachedFocusCellY = int.MinValue;

    private float _windEastMs = 4.2f;
    private float _windNorthMs = 1.6f;
    private double _elapsedTimeSec;

    private ITerrainSource? _map;
    private RenderOrigin? _origin;

    private ShaderMaterial? _flakMaterial;
    private MultiMesh? _flakMm;
    private Rid _flakMmRid;
    private MultiMeshInstance3D? _flakNode;
    private readonly float[] _flakBuf = new float[FlakAndSearchlightModel.MaxActiveFlakPuffs * MultiMeshBulkUpload.StrideTransformColorCustom];
    private int _lastVisibleFlak;
    private int _lastSkyRevision = -1;

    private ShaderMaterial? _beamMaterial;
    private MultiMesh? _beamMm;
    private Rid _beamMmRid;
    private MultiMeshInstance3D? _beamNode;
    private readonly float[] _beamBuf = new float[FlakAndSearchlightModel.MaxActiveSearchlights * MultiMeshBulkUpload.StrideTransformColorCustom];
    private int _lastVisibleBeams;

    private ShaderMaterial? _projectorMaterial;
    private MultiMesh? _projectorMm;
    private Rid _projectorMmRid;
    private MultiMeshInstance3D? _projectorNode;
    private readonly float[] _projectorBuf = new float[FlakAndSearchlightModel.MaxActiveSearchlights * MultiMeshBulkUpload.StrideTransformColorCustom];
    private int _lastVisibleProjectors;

    internal GlobeRender? Globe { get; set; }

    public int VisibleFlakPuffs { get; private set; }
    public int VisibleSearchlights { get; private set; }

    public override void _Ready()
    {
        SetProcess(false);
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

    public void SetMap(ITerrainSource? map)
    {
        _map = map;
        InvalidateSearchlightGrid();
    }

    public void SetWind(double speedMs, double directionFromDeg)
    {
        if (!double.IsFinite(speedMs) || !double.IsFinite(directionFromDeg))
        {
            return;
        }

        double blowRad = (directionFromDeg + 180.0) * Math.PI / 180.0;
        double clamped = Math.Clamp(speedMs, 0.5, 22.0);
        _windEastMs = (float)(Math.Sin(blowRad) * clamped);
        _windNorthMs = (float)(Math.Cos(blowRad) * clamped);
    }

    public void InvalidateSearchlightGrid()
    {
        _cachedFocusCellX = int.MinValue;
        _cachedFocusCellY = int.MinValue;
        _searchlightAnchorCount = 0;
        for (int i = 0; i < _searchlightFrames.Length; i++)
        {
            _searchlightFrames[i].Valid = false;
        }
    }

    public void ClearFlakAnchors()
    {
        _flakAnchorCount = 0;
    }

    /// <summary>
    /// Slaves night volumetric searchlight beams exclusively to real surviving AAA searchlight units
    /// (SP <see cref="IronSkies.FlightModel.Combat.AaaBatteryModel"/> or MP <c>TypeAaaBallisticEvent</c>; Spec 0164).
    /// Passing an empty span keeps synthetic fallback lamps off so destroyed lamps stay extinguished.
    /// </summary>
    public void SetExternalSearchlightBeams(ReadOnlySpan<ExternalSearchlightBeam> beams)
    {
        _useExternalSearchlights = true;
        int n = Math.Min(beams.Length, _externalBeams.Length);
        for (int i = 0; i < n; i++)
        {
            _externalBeams[i] = beams[i];
        }
        _externalBeamCount = n;
    }

    /// <summary>Returns searchlight placement to the legacy synthetic grid (used only under <c>--no-aaa</c>).</summary>
    public void ClearExternalSearchlightBeams()
    {
        _useExternalSearchlights = false;
        _externalBeamCount = 0;
    }

    public void AddFlakAnchor(
        double eastM,
        double northM,
        double altitudeM,
        double velEastMs = 0.0,
        double velNorthMs = 0.0,
        double velUpMs = 0.0,
        float radiusScale = 1.0f,
        uint seed = 0u)
    {
        if (_flakAnchorCount >= MaxFlakAnchors)
        {
            return;
        }

        _flakAnchors[_flakAnchorCount++] = new FlakAndSearchlightModel.FlakAnchor(
            eastM, northM, altitudeM, velEastMs, velNorthMs, velUpMs, radiusScale, seed);
    }

    public void HideAll()
    {
        VisibleFlakPuffs = 0;
        VisibleSearchlights = 0;

        if (_flakMm is not null)
        {
            MultiMeshBulkUpload.Commit(_flakMmRid, _flakNode, _flakBuf, 0, ref _lastVisibleFlak);
        }

        if (_beamMm is not null)
        {
            MultiMeshBulkUpload.Commit(_beamMmRid, _beamNode, _beamBuf, 0, ref _lastVisibleBeams);
        }

        if (_projectorMm is not null)
        {
            MultiMeshBulkUpload.Commit(_projectorMmRid, _projectorNode, _projectorBuf, 0, ref _lastVisibleProjectors);
        }
    }

    public void StepFx(
        double simTimeSec,
        double delta,
        double focusEastM,
        double focusNorthM,
        bool flakEnabled,
        bool searchlightsEnabled,
        bool hasSearchlightTarget,
        double targetEastM,
        double targetNorthM,
        double targetAltitudeM)
    {
        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        float searchlightFactor = searchlightsEnabled
            ? FlakAndSearchlightModel.ComputeSearchlightFactor(sunElev)
            : 0.0f;

        bool runFlak = flakEnabled && _flakAnchorCount > 0;
        bool runSearchlights = searchlightsEnabled && searchlightFactor > 0.0f;

        if (!runFlak && !runSearchlights)
        {
            HideAll();
            return;
        }

        EnsureResources();
        if (_origin is not null && !TopLevel)
        {
            TopLevel = true;
            GlobalTransform = Transform3D.Identity;
        }

        _elapsedTimeSec = double.IsFinite(simTimeSec) && simTimeSec >= 0.0
            ? simTimeSec
            : _elapsedTimeSec + Math.Clamp(delta, 0.0, 0.1);

        long epoch = _origin?.Epoch ?? 0L;
        double originE = _origin?.East ?? 0.0;
        double originN = _origin?.North ?? 0.0;
        GlobeGeodesy.Frame? globeAnchor = Globe is { } g ? g.UnitAt(originE, originN).Basis : null;

        if (runFlak)
        {
            UpdateFlak(originE, originN, globeAnchor, sunElev);
        }
        else if (_flakMm is not null)
        {
            MultiMeshBulkUpload.Commit(_flakMmRid, _flakNode, _flakBuf, 0, ref _lastVisibleFlak);
            VisibleFlakPuffs = 0;
        }

        if (runSearchlights)
        {
            if (_useExternalSearchlights)
            {
                UpdateExternalSearchlights(originE, originN, globeAnchor, searchlightFactor);
            }
            else
            {
                UpdateSearchlights(
                    focusEastM,
                    focusNorthM,
                    originE,
                    originN,
                    epoch,
                    globeAnchor,
                    sunElev,
                    searchlightFactor,
                    hasSearchlightTarget,
                    targetEastM,
                    targetNorthM,
                    targetAltitudeM);
            }
        }
        else
        {
            if (_beamMm is not null)
            {
                MultiMeshBulkUpload.Commit(_beamMmRid, _beamNode, _beamBuf, 0, ref _lastVisibleBeams);
            }
            if (_projectorMm is not null)
            {
                MultiMeshBulkUpload.Commit(_projectorMmRid, _projectorNode, _projectorBuf, 0, ref _lastVisibleProjectors);
            }
            VisibleSearchlights = 0;
        }
    }

    private void UpdateFlak(
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor,
        float sunElev)
    {
        if (_flakMm is null || _flakNode is null || _flakMaterial is null)
        {
            return;
        }

        double groundFloor = (_map is not null && _flakAnchorCount > 0)
            ? _map.HeightAt(_flakAnchors[0].EastM, _flakAnchors[0].NorthM) + FlakAndSearchlightModel.FlakMinGroundClearanceM
            : FlakAndSearchlightModel.FlakMinGroundClearanceM;

        int count = FlakAndSearchlightModel.EvaluateFlakBarrage(
            _flakAnchors.AsSpan(0, _flakAnchorCount),
            _elapsedTimeSec,
            _windEastMs,
            _windNorthMs,
            groundFloor,
            _flakSamples);

        VisibleFlakPuffs = count;
        if (count == 0)
        {
            MultiMeshBulkUpload.Commit(_flakMmRid, _flakNode, _flakBuf, 0, ref _lastVisibleFlak);
            return;
        }

        int skyRev = SkyAtmosphereModel.CurrentRevision;
        if (skyRev != _lastSkyRevision)
        {
            _lastSkyRevision = skyRev;
            SkyAtmosphereState sky = SkyAtmosphereModel.Current;
            (float sx, float sy, float sz) = SkyAtmosphereModel.CurrentSunDirection;
            _flakMaterial.SetShaderParameter(SunDirParam, new Vector3(sx, sy, sz));
            _flakMaterial.SetShaderParameter(SunColorParam, SkyAtmosphereApplier.ToColor(sky.DirectionalLightColor));
            _flakMaterial.SetShaderParameter(SunEnergyParam, sky.DirectionalLightEnergy);
            _flakMaterial.SetShaderParameter(SkyHorizonParam, SkyAtmosphereApplier.ToColor(sky.SkyHorizonColor));
            _flakMaterial.SetShaderParameter(SkyTopParam, SkyAtmosphereApplier.ToColor(sky.SkyTopColor));
        }

        float nightFactor = FlakAndSearchlightModel.ComputeSearchlightFactor(sunElev);

        // Record indices of currently flashing puffs (typically 0..4) for subtle night bounce lighting.
        Span<int> flashIndices = stackalloc int[8];
        int flashCount = 0;
        for (int i = 0; i < count && flashCount < flashIndices.Length; i++)
        {
            if (_flakSamples[i].FlashIntensity > 0.05f)
            {
                flashIndices[flashCount++] = i;
            }
        }

        for (int i = 0; i < count; i++)
        {
            ref readonly FlakAndSearchlightModel.FlakBurstSample s = ref _flakSamples[i];
            Vector3 pos = ComputePoint(s.EastM, s.NorthM, s.AltitudeM, originE, originN, globeAnchor);

            float nearbyFlash = 0.0f;
            if (nightFactor > 0.01f && flashCount > 0)
            {
                for (int f = 0; f < flashCount; f++)
                {
                    int fi = flashIndices[f];
                    if (fi == i)
                    {
                        continue;
                    }

                    ref readonly FlakAndSearchlightModel.FlakBurstSample src = ref _flakSamples[fi];
                    double de = s.EastM - src.EastM;
                    double dn = s.NorthM - src.NorthM;
                    double du = s.AltitudeM - src.AltitudeM;
                    double d2 = de * de + dn * dn + du * du;
                    if (d2 < 260.0 * 260.0)
                    {
                        float att = 1.0f - (float)(Math.Sqrt(d2) / 260.0);
                        float contrib = att * att * src.FlashIntensity;
                        if (contrib > nearbyFlash)
                        {
                            nearbyFlash = contrib;
                        }
                    }
                }
            }

            float diameter = s.RadiusM * 2.0f;
            var tf = new Transform3D(Basis.FromScale(new Vector3(diameter, diameter, diameter)), pos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _flakBuf,
                i,
                in tf,
                new Color(nearbyFlash, nightFactor, 0.0f, 1.0f),
                new Color(s.AgeNorm, s.FlashIntensity, s.Seed, s.Opacity));
        }

        MultiMeshBulkUpload.Commit(_flakMmRid, _flakNode, _flakBuf, count, ref _lastVisibleFlak);
    }

    private void UpdateExternalSearchlights(
        double originE,
        double originN,
        GlobeGeodesy.Frame? globeAnchor,
        float searchlightFactor)
    {
        if (_beamMm is null || _beamNode is null || _beamMaterial is null
            || _projectorMm is null || _projectorNode is null || _projectorMaterial is null)
        {
            return;
        }

        if (_externalBeamCount <= 0)
        {
            MultiMeshBulkUpload.Commit(_beamMmRid, _beamNode, _beamBuf, 0, ref _lastVisibleBeams);
            MultiMeshBulkUpload.Commit(_projectorMmRid, _projectorNode, _projectorBuf, 0, ref _lastVisibleProjectors);
            VisibleSearchlights = 0;
            return;
        }

        float shaderTime = (float)(_elapsedTimeSec % 10_000.0);
        _beamMaterial.SetShaderParameter(BeamTimeParam, shaderTime);
        _beamMaterial.SetShaderParameter(NightFactorParam, searchlightFactor);
        _projectorMaterial.SetShaderParameter(NightFactorParam, searchlightFactor);
        _projectorMaterial.SetShaderParameter(FlareTimeParam, shaderTime);

        int written = 0;
        for (int i = 0; i < _externalBeamCount && written < FlakAndSearchlightModel.MaxActiveSearchlights; i++)
        {
            ref readonly ExternalSearchlightBeam ext = ref _externalBeams[i];
            ComputeFrame(
                ext.BaseEastM,
                ext.BaseNorthM,
                ext.BaseAltitudeM + FlakAndSearchlightModel.SearchlightProjectorLiftM,
                originE,
                originN,
                globeAnchor,
                out Vector3 basePos,
                out Vector3 eastAxis,
                out Vector3 northAxis,
                out Vector3 upAxis);

            Vector3 beamDir = (eastAxis * ext.DirEast + northAxis * ext.DirNorth + upAxis * ext.DirUp).Normalized();
            if (beamDir.LengthSquared() < 0.25f)
            {
                beamDir = upAxis;
            }

            Vector3 refAxis = MathF.Abs(beamDir.Y) < 0.92f ? Vector3.Up : Vector3.Right;
            Vector3 colX = refAxis.Cross(beamDir).Normalized();
            Vector3 colZ = colX.Cross(beamDir).Normalized();

            float phaseSeed = ((ext.Seed ^ (ext.Seed >> 16)) & 0xFFFFu) * (1.0f / 65536.0f);
            float lengthM = ext.Locked ? 5_200.0f : 4_200.0f;
            float tipRadiusM = lengthM * (ext.Locked ? 0.032f : 0.042f);
            float intensity = searchlightFactor * (ext.Locked ? 1.15f : 0.85f);

            var coneBasis = new Basis(colX * tipRadiusM, beamDir * lengthM, colZ * tipRadiusM);
            Color tint = BeamTintCool.Lerp(BeamTintWarm, (phaseSeed * 3.7f) % 1.0f);

            var coneTf = new Transform3D(coneBasis, basePos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _beamBuf, written, in coneTf, tint, new Color(lengthM, intensity, phaseSeed, tipRadiusM));

            var projTf = new Transform3D(Basis.Identity, basePos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _projectorBuf,
                written,
                in projTf,
                ProjectorLampColor,
                new Color(FlakAndSearchlightModel.SearchlightProjectorDiameterM, 0.25f, phaseSeed, intensity * 1.45f));
            written++;
        }

        VisibleSearchlights = written;
        MultiMeshBulkUpload.Commit(_beamMmRid, _beamNode, _beamBuf, written, ref _lastVisibleBeams);
        MultiMeshBulkUpload.Commit(_projectorMmRid, _projectorNode, _projectorBuf, written, ref _lastVisibleProjectors);
    }

    private void UpdateSearchlights(
        double focusEastM,
        double focusNorthM,
        double originE,
        double originN,
        long epoch,
        GlobeGeodesy.Frame? globeAnchor,
        float sunElev,
        float searchlightFactor,
        bool hasTarget,
        double targetEastM,
        double targetNorthM,
        double targetAltitudeM)
    {
        if (_beamMm is null || _beamNode is null || _beamMaterial is null
            || _projectorMm is null || _projectorNode is null || _projectorMaterial is null)
        {
            return;
        }

        int focusCellX = (int)Math.Floor(focusEastM / FlakAndSearchlightModel.SearchlightGridCellSizeM);
        int focusCellY = (int)Math.Floor(focusNorthM / FlakAndSearchlightModel.SearchlightGridCellSizeM);
        if (focusCellX != _cachedFocusCellX || focusCellY != _cachedFocusCellY)
        {
            RebuildSearchlightGrid(focusEastM, focusNorthM, focusCellX, focusCellY);
        }

        if (_searchlightAnchorCount == 0)
        {
            MultiMeshBulkUpload.Commit(_beamMmRid, _beamNode, _beamBuf, 0, ref _lastVisibleBeams);
            MultiMeshBulkUpload.Commit(_projectorMmRid, _projectorNode, _projectorBuf, 0, ref _lastVisibleProjectors);
            VisibleSearchlights = 0;
            return;
        }

        float shaderTime = (float)(_elapsedTimeSec % 10_000.0);
        _beamMaterial.SetShaderParameter(BeamTimeParam, shaderTime);
        _beamMaterial.SetShaderParameter(NightFactorParam, searchlightFactor);

        _projectorMaterial.SetShaderParameter(NightFactorParam, searchlightFactor);
        _projectorMaterial.SetShaderParameter(FlareTimeParam, shaderTime);

        int written = 0;
        for (int i = 0; i < _searchlightAnchorCount && written < FlakAndSearchlightModel.MaxActiveSearchlights; i++)
        {
            ref readonly FlakAndSearchlightModel.SearchlightAnchor site = ref _searchlightAnchors[i];
            FlakAndSearchlightModel.SearchlightBeamSample beam = FlakAndSearchlightModel.EvaluateSearchlightBeam(
                in site,
                _elapsedTimeSec,
                sunElev,
                hasTarget,
                targetEastM,
                targetNorthM,
                targetAltitudeM);

            if (!beam.Active)
            {
                continue;
            }

            ref SiteFrameCache frame = ref _searchlightFrames[i];
            if (!frame.Valid
                || frame.CachedEpoch != epoch
                || frame.CachedOriginEast != originE
                || frame.CachedOriginNorth != originN)
            {
                ComputeFrame(
                    site.EastM,
                    site.NorthM,
                    site.GroundAltitudeM + FlakAndSearchlightModel.SearchlightProjectorLiftM,
                    originE,
                    originN,
                    globeAnchor,
                    out frame.BasePos,
                    out frame.EastAxis,
                    out frame.NorthAxis,
                    out frame.UpAxis);
                frame.CachedEpoch = epoch;
                frame.CachedOriginEast = originE;
                frame.CachedOriginNorth = originN;
                frame.Valid = true;
            }

            Vector3 beamDir = (frame.EastAxis * beam.DirEast
                + frame.NorthAxis * beam.DirNorth
                + frame.UpAxis * beam.DirUp).Normalized();

            // Build right-handed orthonormal basis with +Y along beamDir (determinant > 0 for cull_back).
            Vector3 refAxis = MathF.Abs(beamDir.Y) < 0.92f ? Vector3.Up : Vector3.Right;
            Vector3 colX = refAxis.Cross(beamDir).Normalized();
            Vector3 colZ = colX.Cross(beamDir).Normalized();

            var coneBasis = new Basis(
                colX * beam.TipRadiusM,
                beamDir * beam.LengthM,
                colZ * beam.TipRadiusM);

            Color tint = BeamTintCool.Lerp(BeamTintWarm, (beam.PhaseSeed * 3.7f) % 1.0f);

            var coneTf = new Transform3D(coneBasis, frame.BasePos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _beamBuf,
                written,
                in coneTf,
                tint,
                new Color(beam.LengthM, beam.Intensity, beam.PhaseSeed, beam.TipRadiusM));

            // Tiny pin-point ground searchlight projector glow orb (<= 4 m) seated at beam base.
            var projTf = new Transform3D(Basis.Identity, frame.BasePos);
            MultiMeshBulkUpload.WriteTransformColorCustom(
                _projectorBuf,
                written,
                in projTf,
                ProjectorLampColor,
                new Color(
                    FlakAndSearchlightModel.SearchlightProjectorDiameterM,
                    0.25f, // crisp jewel lamp + soft halo mode in airfield_flare.gdshader
                    beam.PhaseSeed,
                    beam.Intensity * 1.45f));

            written++;
        }

        VisibleSearchlights = written;
        MultiMeshBulkUpload.Commit(_beamMmRid, _beamNode, _beamBuf, written, ref _lastVisibleBeams);
        MultiMeshBulkUpload.Commit(_projectorMmRid, _projectorNode, _projectorBuf, written, ref _lastVisibleProjectors);
    }

    private void RebuildSearchlightGrid(double focusEastM, double focusNorthM, int focusCellX, int focusCellY)
    {
        _cachedFocusCellX = focusCellX;
        _cachedFocusCellY = focusCellY;

        int candCount = 0;
        for (int dy = -2; dy <= 2; dy++)
        {
            for (int dx = -2; dx <= 2; dx++)
            {
                int cx = focusCellX + dx;
                int cy = focusCellY + dy;
                FlakAndSearchlightModel.ComputeSearchlightCellSite(
                    cx, cy, out double eastM, out double northM, out uint seed, out bool preferred);

                double groundY = _map?.HeightAt(eastM, northM) ?? 40.0;
                if (!double.IsFinite(groundY) || groundY <= MinDryLandAltitudeM)
                {
                    continue;
                }

                double de = eastM - focusEastM;
                double dn = northM - focusNorthM;
                _candidateScratch[candCount++] = new SearchlightCandidate
                {
                    Anchor = new FlakAndSearchlightModel.SearchlightAnchor(eastM, northM, groundY, seed),
                    DistSq = de * de + dn * dn,
                    Preferred = preferred,
                };
            }
        }

        // Insertion sort by (preferred first, then distance) so up to 10 nearby land batteries
        // stay firmly planted around towns/airfields without any heap allocation.
        for (int i = 1; i < candCount; i++)
        {
            SearchlightCandidate key = _candidateScratch[i];
            int j = i - 1;
            while (j >= 0 && CompareCandidates(key, _candidateScratch[j]) < 0)
            {
                _candidateScratch[j + 1] = _candidateScratch[j];
                j--;
            }
            _candidateScratch[j + 1] = key;
        }

        int count = Math.Min(candCount, FlakAndSearchlightModel.MaxActiveSearchlights);
        _searchlightAnchorCount = count;
        for (int i = 0; i < count; i++)
        {
            _searchlightAnchors[i] = _candidateScratch[i].Anchor;
            _searchlightFrames[i].Valid = false;
        }
    }

    private static int CompareCandidates(in SearchlightCandidate a, in SearchlightCandidate b)
    {
        if (a.Preferred != b.Preferred)
        {
            return a.Preferred ? -1 : 1;
        }

        return a.DistSq.CompareTo(b.DistSq);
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
        out Vector3 basePos,
        out Vector3 eastAxis,
        out Vector3 northAxis,
        out Vector3 upAxis)
    {
        if (Globe is { } globe && globeAnchor is { } anchor)
        {
            GlobeGeodesy.Frame surf = globe.SurfaceAt(eastM, northM);
            basePos = SimBridge.ToGodot(anchor.ToLocalVector(surf.Origin - anchor.Origin + surf.Up * altitudeM));
            eastAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.East));
            northAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.North));
            upAxis = SimBridge.ToGodot(anchor.ToLocalVector(surf.Up));
            return;
        }

        basePos = new Vector3((float)(eastM - originE), (float)altitudeM, (float)-(northM - originN));
        eastAxis = Vector3.Right;
        northAxis = Vector3.Forward; // (0, 0, -1) in Godot = +north
        upAxis = Vector3.Up;
    }

    private void EnsureResources()
    {
        if (_flakNode is not null)
        {
            return;
        }

        var bounds = new Aabb(new Vector3(-30_000f, -2_000f, -30_000f), new Vector3(60_000f, 18_000f, 60_000f));

        // 1. Batched heavy AA flak bursts (<= 48 instances, single draw call).
        _flakMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/flak_burst.gdshader"),
            RenderPriority = 3,
        };
        var flakQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _flakMaterial,
        };
        _flakMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = FlakAndSearchlightModel.MaxActiveFlakPuffs,
            VisibleInstanceCount = 0,
            Mesh = flakQuad,
            CustomAabb = bounds,
        };
        _flakMmRid = _flakMm.GetRid();
        _flakNode = new MultiMeshInstance3D
        {
            Name = "FlakBursts",
            Multimesh = _flakMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_flakNode);

        // 2. Batched night air-raid searchlight cones (<= 10 instances, single draw call).
        _beamMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/searchlight_beam.gdshader"),
            RenderPriority = 1,
        };
        ArrayMesh coneMesh = BuildSearchlightConeMesh(_beamMaterial);
        _beamMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = FlakAndSearchlightModel.MaxActiveSearchlights,
            VisibleInstanceCount = 0,
            Mesh = coneMesh,
            CustomAabb = bounds,
        };
        _beamMmRid = _beamMm.GetRid();
        _beamNode = new MultiMeshInstance3D
        {
            Name = "SearchlightBeams",
            Multimesh = _beamMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_beamNode);

        // 3. Batched pin-point ground searchlight projector orbs (<= 10 instances, <= 4 m diameter).
        _projectorMaterial = new ShaderMaterial
        {
            Shader = GD.Load<Shader>("res://assets/shaders/airfield_flare.gdshader"),
            RenderPriority = 2,
        };
        _projectorMaterial.SetShaderParameter(DistanceScaleGainParam, 0.0005f);
        _projectorMaterial.SetShaderParameter(MaxDistanceBoostParam, 0.8f);
        _projectorMaterial.SetShaderParameter(DistanceAttenuationParam, 0.00009f);
        _projectorMaterial.SetShaderParameter(DirectionalForwardParam, 0.0f);
        var projQuad = new QuadMesh
        {
            Size = Vector2.One,
            Material = _projectorMaterial,
        };
        _projectorMm = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = FlakAndSearchlightModel.MaxActiveSearchlights,
            VisibleInstanceCount = 0,
            Mesh = projQuad,
            CustomAabb = bounds,
        };
        _projectorMmRid = _projectorMm.GetRid();
        _projectorNode = new MultiMeshInstance3D
        {
            Name = "SearchlightProjectors",
            Multimesh = _projectorMm,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            GIMode = GeometryInstance3D.GIModeEnum.Disabled,
            CustomAabb = bounds,
            Visible = false,
        };
        AddChild(_projectorNode);
    }

    /// <summary>
    /// Builds an open-ended subdivided frustum cone along <c>+Y</c> (<c>y in [0, 1]</c>,
    /// <c>r0 = 0.007 -&gt; r1 = 1.0</c>, 32 radial segments x 16 height rings) with clockwise
    /// outward-facing Godot triangles and smooth outward frustum normals.
    /// </summary>
    private static ArrayMesh BuildSearchlightConeMesh(Material material)
    {
        int cols = ConeRadialSegments + 1;
        int rows = ConeRings + 1;
        int vertCount = cols * rows;
        int indexCount = ConeRadialSegments * ConeRings * 6;

        var vertices = new Vector3[vertCount];
        var normals = new Vector3[vertCount];
        var uvs = new Vector2[vertCount];
        var indices = new int[indexCount];

        const float drDy = 1.0f - ConeBaseRadiusNorm;

        int v = 0;
        for (int r = 0; r < rows; r++)
        {
            float y = (float)r / ConeRings;
            // Concentrate extra ring resolution near the bright lower throat while keeping smooth coverage aloft.
            float yShaped = y * y * 0.35f + y * 0.65f;
            float radius = ConeBaseRadiusNorm + drDy * yShaped;

            for (int c = 0; c < cols; c++)
            {
                float u = (float)c / ConeRadialSegments;
                float angle = u * MathF.PI * 2.0f;
                float ca = MathF.Cos(angle);
                float sa = MathF.Sin(angle);

                vertices[v] = new Vector3(ca * radius, yShaped, sa * radius);
                normals[v] = new Vector3(ca, -drDy, sa).Normalized();
                uvs[v] = new Vector2(u, yShaped);
                v++;
            }
        }

        int idx = 0;
        for (int r = 0; r < ConeRings; r++)
        {
            for (int c = 0; c < ConeRadialSegments; c++)
            {
                int v00 = r * cols + c;
                int v10 = v00 + 1;
                int v01 = (r + 1) * cols + c;
                int v11 = v01 + 1;

                // Clockwise winding when viewed from outside (+cos, 0, +sin).
                indices[idx++] = v00;
                indices[idx++] = v10;
                indices[idx++] = v11;

                indices[idx++] = v00;
                indices[idx++] = v11;
                indices[idx++] = v01;
            }
        }

        var arrays = new Godot.Collections.Array();
        arrays.Resize((int)Mesh.ArrayType.Max);
        arrays[(int)Mesh.ArrayType.Vertex] = vertices;
        arrays[(int)Mesh.ArrayType.Normal] = normals;
        arrays[(int)Mesh.ArrayType.TexUV] = uvs;
        arrays[(int)Mesh.ArrayType.Index] = indices;

        var mesh = new ArrayMesh();
        mesh.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);
        mesh.SurfaceSetMaterial(0, material);
        return mesh;
    }
}
