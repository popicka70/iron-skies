using System;
using Godot;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game.World;

/// <summary>The cloud shadow maps as shaders need them, relative to the render origin (spec 0084).</summary>
/// <param name="Centers">Near map in x (east) and y (north), far map in z and w.</param>
/// <param name="Slope">Metres the ray to the sun goes east and north per metre up.</param>
/// <param name="TopM">Height above which there is no cloud.</param>
/// <param name="ShowSecond">Which of the two pictures is finished.</param>
/// <param name="ProbeRevision">Monotonic revision bumped (throttled) when the cloud reflection dome updates.</param>
public readonly record struct CloudShadowBinding(
    Texture2D? First, Texture2D? Second, bool ShowSecond, Vector4 Centers, Vector2 Slope, float TopM, float Strength,
    int ProbeRevision = 0);

/// <summary>
/// Draws the cloud shadow maps: one picture with the near map on the left and the far map on the right.
/// Drawing is spread over several frames into a second picture, which then takes the place of the first,
/// so the cost per frame stays small and no shader ever sees half of an update. Both pictures stay bound:
/// a new global texture makes Godot rebuild every material that uses it (1 ms on the main thread).
/// </summary>
public sealed partial class VolumetricCloudsCompositorEffect
{
    private const int ShadowSlices = 32;         // frames per update
    private const int SkylightDim = 128;         // bottom strip height for 128^2 spatial skylight + 128^2 reflection dome
    private const int ShadowRestFrames = 2;      // until no frame reads the old picture any more
    private const double ShadowMaxAgeSec = 0.1;
    private const double ProbeMinIntervalSec = 2.5;
    private const double ProbeMinMoveM = 350.0;

    private struct ShadowPicture
    {
        public Rid Texture;
        public Rid UniformSet;
        public CloudShadowWindow Window;
        public float TopM;
        public CloudDrift Drift;
    }

    // Render thread.
    private readonly ShadowPicture[] _shadows = new ShadowPicture[2];
    private CloudShadowWindow _shadowJob;
    private float _shadowJobTopM;
    private double _shadowJobTimeSec = double.NaN;
    private CloudDrift _shadowJobDrift;
    private int _shadowDim;
    private int _shadowBack;
    private int _shadowFirstSlice;
    private int _shadowNextSlice = ShadowSlices;
    private int _shadowReadyFrame;
    private double _shadowJobCamEastM;
    private double _shadowJobCamNorthM;
    private double _lastProbeTimeSec = double.NaN;
    private double _lastProbeEastM;
    private double _lastProbeNorthM;
    private bool _lastProbeHadClouds;
    private int _probeRevision;

    // Shared with the main thread, under _stateLock.
    private Rid _shadowRidA;
    private Rid _shadowRidB;
    private int _shownShadowSlot = -1; // -1: no finished picture
    private CloudShadowWindow _shownShadow;
    private float _shownShadowTopM;
    private CloudDrift _shownShadowDrift;
    private int _shownProbeRevision;

    // Main thread: one wrapper per picture.
    private readonly Texture2Drd?[] _shadowTextures = new Texture2Drd?[2];

    internal bool TryGetShadowBinding(RenderOrigin origin, out CloudShadowBinding binding)
    {
        binding = default;
        int slot, probeRev;
        CloudShadowWindow w;
        float topM;
        CloudDrift drawn;
        Rid first, second;
        lock (_stateLock)
        {
            (slot, w, topM, drawn, probeRev) =
                (_shownShadowSlot, _shownShadow, _shownShadowTopM, _shownShadowDrift, _shownProbeRevision);
            (first, second) = (_shadowRidA, _shadowRidB);
        }

        if (!Enabled || _disposed || slot < 0 || !first.IsValid || !second.IsValid)
        {
            return false;
        }

        if (_shadowTextures[0]?.TextureRdRid != first || _shadowTextures[1]?.TextureRdRid != second)
        {
            _shadowTextures[0] = new Texture2Drd { TextureRdRid = first };
            _shadowTextures[1] = new Texture2Drd { TextureRdRid = second };
        }

        // The picture is up to a second old; it moves on with the clouds.
        double east = _maps.Drift.LowEastM - drawn.LowEastM - origin.East;
        double north = _maps.Drift.LowNorthM - drawn.LowNorthM - origin.North;
        binding = new CloudShadowBinding(
            _shadowTextures[0], _shadowTextures[1], slot == 1,
            new Vector4(
                (float)(w.NearEastM + east), (float)(w.NearNorthM + north),
                (float)(w.FarEastM + east), (float)(w.FarNorthM + north)),
            new Vector2((float)w.SlopeEast, (float)w.SlopeNorth), topM, (float)w.Strength, probeRev);
        return true;
    }

    // Decides which rows to draw in this frame; the uniform block carries the answer.
    private void PlanShadowMaps(
        RenderingDevice rd, in VolumetricCloudFrameState state, bool reset, bool mapsChanged)
    {
        CloudShadowWindow want = PhysicalAtmosphere.SunIsMainLight || !state.Atmosphere.Physical
            ? VolumetricCloudModel.ShadowWindow(
                state.CamAbsEastM, state.CamAbsNorthM,
                state.SunDirection.X, -state.SunDirection.Z, state.SunDirection.Y, state.Quality)
            : default;
        // The ray march needs a picture even without a sun.
        int dim = want.Active ? want.Resolution : Math.Max(_shadowDim, 512);
        if (dim != _shadowDim)
        {
            CreateShadowPictures(rd, dim);
        }

        if (!want.Active || !_shadowPipeline.IsValid)
        {
            StopShadowMaps();
            return;
        }


        bool first = !_shadows[1 - _shadowBack].Window.Active;
        bool all = reset || first;
        if (_shadowNextSlice >= ShadowSlices || all)
        {
            CloudShadowWindow shown = _shadowJob;
            bool stale = all || mapsChanged || want != shown
                || !(Math.Abs(state.SimTimeSec - _shadowJobTimeSec) < ShadowMaxAgeSec);
            if (!stale || (!all && _frameIndex < _shadowReadyFrame))
            {
                _shadowFirstSlice = _shadowNextSlice = ShadowSlices;
                return;
            }

            (_shadowJob, _shadowJobTopM, _shadowJobTimeSec) = (want, state.GlobalMaxTopMslM, state.SimTimeSec);
            (_shadowJobCamEastM, _shadowJobCamNorthM) = (state.CamAbsEastM, state.CamAbsNorthM);
            _shadowJobDrift = state.Drift;
            _shadowNextSlice = 0;
            if (reset)
            {
                _lastProbeTimeSec = double.NaN;
            }
        }

        _shadowFirstSlice = _shadowNextSlice;
        _shadowNextSlice = all ? ShadowSlices : _shadowNextSlice + 1;
    }

    private void WriteShadowJob(in VolumetricCloudFrameState state, Span<float> f, ref int o)
    {
        ref readonly CloudShadowWindow job = ref _shadowJob;
        // Later rows follow the clouds, so that all rows show them where they were at the first one.
        double east = state.Drift.LowEastM - _shadowJobDrift.LowEastM - state.RenderOriginEastM;
        double north = state.Drift.LowNorthM - _shadowJobDrift.LowNorthM - state.RenderOriginNorthM;
        f[o++] = (float)(job.NearEastM + east);
        f[o++] = (float)(job.NearNorthM + north);
        f[o++] = (float)(job.FarEastM + east);
        f[o++] = (float)(job.FarNorthM + north);
        f[o++] = job.Resolution;
        f[o++] = _shadowFirstSlice * (job.Resolution / ShadowSlices);
        f[o++] = (float)job.SlopeEast;
        f[o++] = (float)job.SlopeNorth;

        // The finished picture, for sunbeams.
        ref readonly ShadowPicture shown = ref _shadows[1 - _shadowBack];
        east = state.Drift.LowEastM - shown.Drift.LowEastM - state.RenderOriginEastM;
        north = state.Drift.LowNorthM - shown.Drift.LowNorthM - state.RenderOriginNorthM;
        f[o++] = (float)(shown.Window.NearEastM + east);
        f[o++] = (float)(shown.Window.NearNorthM + north);
        f[o++] = (float)(shown.Window.FarEastM + east);
        f[o++] = (float)(shown.Window.FarNorthM + north);
        f[o++] = (float)shown.Window.SlopeEast;
        f[o++] = (float)shown.Window.SlopeNorth;
        f[o++] = shown.TopM;
        f[o++] = (float)shown.Window.Strength;
        int slices = Math.Max(_shadowNextSlice - _shadowFirstSlice, 0);
        int shadowRows = job.Resolution > 0 ? slices * (job.Resolution / ShadowSlices) : 0;
        int stripFirst = _shadowFirstSlice * (SkylightDim / ShadowSlices);
        int stripRows = slices * (SkylightDim / ShadowSlices);
        f[o++] = state.SunBelowClouds;
        f[o++] = shadowRows;
        f[o++] = stripFirst;
        f[o++] = stripRows;
    }

    private void DrawShadowMaps(RenderingDevice rd, long computeList)
    {
        int slices = _shadowNextSlice - _shadowFirstSlice;
        if (slices <= 0 || !_shadowJob.Active)
        {
            return;
        }

        ref ShadowPicture picture = ref _shadows[_shadowBack];
        if (!picture.UniformSet.IsValid || !rd.UniformSetIsValid(picture.UniformSet))
        {
            picture.UniformSet = UniformSetCacheRD.GetCache(_shadowShader, 0,
            [
                MakeUniform(RenderingDevice.UniformType.UniformBuffer, 0, _uboRid),
                MakeSamplerTextureUniform(1, _samplerRepeatLinear, _baseNoiseTex),
                MakeSamplerTextureUniform(2, _samplerRepeatLinear, _detailNoiseTex),
                MakeSamplerTextureUniform(3, _samplerRepeatLinear, _curlNoiseTex),
                MakeSamplerTextureUniform(4, _samplerClampLinear, _mapTextures!.Shown0),
                MakeSamplerTextureUniform(5, _samplerClampLinear, _mapTextures.Shown1),
                MakeUniform(RenderingDevice.UniformType.Image, 6, picture.Texture),
                MakeSamplerTextureUniform(7, _samplerClampLinear, _mapTextures.ShownRegional),
            ]);
        }

        int shadowRows = _shadowDim * slices / ShadowSlices;
        int stripRows = SkylightDim * slices / ShadowSlices;
        rd.ComputeListBindComputePipeline(computeList, _shadowPipeline);
        rd.ComputeListBindUniformSet(computeList, picture.UniformSet, 0);
        rd.ComputeListDispatch(
            computeList, (uint)(_shadowDim / 4), (uint)((shadowRows + stripRows + 7) / 8), 1);
        if (_shadowNextSlice < ShadowSlices)
        {
            return;
        }

        // Throttle sky-cubemap probe refreshes strictly (initial/reset, >= 2.5 s, or >= 350 m movement)
        // so Forward+ never re-bakes sky cubemaps per frame.
        double moveSq = (_shadowJobCamEastM - _lastProbeEastM) * (_shadowJobCamEastM - _lastProbeEastM)
            + (_shadowJobCamNorthM - _lastProbeNorthM) * (_shadowJobCamNorthM - _lastProbeNorthM);
        bool refreshProbe = double.IsNaN(_lastProbeTimeSec)
            || !_lastProbeHadClouds
            || Math.Abs(_shadowJobTimeSec - _lastProbeTimeSec) >= ProbeMinIntervalSec
            || moveSq >= ProbeMinMoveM * ProbeMinMoveM;
        if (refreshProbe)
        {
            _probeRevision++;
            _lastProbeTimeSec = _shadowJobTimeSec;
            _lastProbeEastM = _shadowJobCamEastM;
            _lastProbeNorthM = _shadowJobCamNorthM;
            _lastProbeHadClouds = true;
        }

        (picture.Window, picture.TopM, picture.Drift) = (_shadowJob, _shadowJobTopM, _shadowJobDrift);
        lock (_stateLock)
        {
            (_shownShadowSlot, _shownShadow) = (_shadowBack, picture.Window);
            (_shownShadowTopM, _shownShadowDrift) = (picture.TopM, picture.Drift);
            _shownProbeRevision = _probeRevision;
        }

        _shadowBack = 1 - _shadowBack;
        _cachedRaySet = default; // reads the finished picture
        _shadowReadyFrame = _frameIndex + ShadowRestFrames;
    }

    private void CreateShadowPictures(RenderingDevice rd, int dim)
    {
        for (int i = 0; i < 2; i++)
        {
            if (_shadows[i].Texture.IsValid)
            {
                _retiredTextures.Add((_shadows[i].Texture, _frameIndex + RetiredTextureGraceFrames));
            }

            _shadows[i] = new ShadowPicture
            {
                Texture = Create2DTexture(
                    rd, 2 * dim, dim + SkylightDim, RenderingDevice.DataFormat.R16G16B16A16Sfloat,
                    RenderingDevice.TextureUsageBits.SamplingBit | RenderingDevice.TextureUsageBits.StorageBit),
            };
        }

        _shadowDim = dim;
        _cachedRaySet = default;
        StopShadowMaps();
        lock (_stateLock)
        {
            (_shadowRidA, _shadowRidB) = (_shadows[0].Texture, _shadows[1].Texture);
        }
    }

    // Without a map, shaders use the mean share of the sun.
    private void StopShadowMaps()
    {
        _shadows[0].Window = _shadows[1].Window = _shadowJob = default;
        _shadowFirstSlice = _shadowNextSlice = ShadowSlices;
        if (_lastProbeHadClouds)
        {
            _lastProbeHadClouds = false;
            _lastProbeTimeSec = double.NaN;
            _probeRevision++;
        }
        lock (_stateLock)
        {
            (_shownShadowSlot, _shownShadow) = (-1, default);
            _shownProbeRevision = _probeRevision;
        }
    }

    private void ForgetShadowMaps()
    {
        lock (_stateLock)
        {
            (_shownShadowSlot, _shownShadow) = (-1, default);
            (_shadowRidA, _shadowRidB) = (default, default);
        }

        for (int i = 0; i < 2; i++)
        {
            if (_shadowTextures[i] is { } texture)
            {
                texture.TextureRdRid = default;
            }

            _shadowTextures[i] = null;
        }
    }

    private void FreeShadowMaps(RenderingDevice rd)
    {
        for (int i = 0; i < 2; i++)
        {
            FreeRid(rd, _shadows[i].Texture);
            _shadows[i] = default;
        }

        _shadowDim = 0;
    }
}
