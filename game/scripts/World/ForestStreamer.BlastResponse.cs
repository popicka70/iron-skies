using System;
using Godot;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// External expanding blast-wave descriptor pushed into <see cref="ForestStreamer.UpdateForestBlastWaves"/>
/// (e.g. sourced directly from <c>DetonationFxSystem.ActiveShockwaves</c>).
/// </summary>
public readonly record struct ForestBlastWaveInput(
    double EpicenterEastM,
    double EpicenterNorthM,
    double EpicenterAltM,
    float FrontRadiusM,
    float MaxRadiusM,
    float ImpulseStrength01,
    float BandWidthM,
    float DampingPhaseRad);

public sealed partial class ForestStreamer
{
    public const int MaxForestBlastWaves = 8;
    public const int MaxForestBlastScars = 32;

    private static readonly StringName ParamActiveBlastWaves = new("active_blast_waves");
    private static readonly StringName ParamBlastWavePosRad = new("blast_wave_pos_rad");
    private static readonly StringName ParamBlastWaveParams = new("blast_wave_params");
    private static readonly StringName ParamActiveBlastScars = new("active_blast_scars");
    private static readonly StringName ParamBlastScars = new("blast_scars");
    private static readonly StringName ParamBlastScarParams = new("blast_scar_params");

    private struct ForestWaveSlot
    {
        public bool Active;
        public double EastM, NorthM, AltM, EquivalentTntKg;
        public float AgeSec, MaxRadiusM, BandWidthM, PeakImpulse01, DurationSec;
    }

    private struct ForestScarSlot
    {
        public bool Active;
        public double EastM, NorthM, AltM;
        public float FlattenRadiusM, StripRadiusM, CharStrength01;
    }

    private readonly ForestWaveSlot[] _blastWaves = new ForestWaveSlot[MaxForestBlastWaves];
    private readonly ForestScarSlot[] _blastScars = new ForestScarSlot[MaxForestBlastScars];
    private readonly Vector4[] _wavePosRadUniform = new Vector4[MaxForestBlastWaves];
    private readonly Vector4[] _waveParamsUniform = new Vector4[MaxForestBlastWaves];
    private readonly Vector4[] _scarPosRadUniform = new Vector4[MaxForestBlastScars];
    private readonly Vector4[] _scarParamsUniform = new Vector4[MaxForestBlastScars];

    private int _waveCursor;
    private int _scarCursor;
    private int _internalWaveCount;
    private int _activeScarCount;
    private int _maxWaveBudget = 6;
    private int _maxScarBudget = MaxForestBlastScars;
    private double _maxWaveRangeM = 2000.0;
    private long _lastBlastOriginEpoch = long.MinValue;
    private bool _scarsDirty;
    private bool _blastUniformsZeroed = true;

    /// <summary>Optional pooled destruction FX manager for torn leaf &amp; wood splinter bursts.</summary>
    public EntityDestructionFx? BlastDestructionFx { get; set; }
    public int ActiveBlastWaveCount { get; private set; }
    public int ActiveBlastScarCount => _activeScarCount;

    /// <summary>Applies ADR-0042 quality preset caps to forest shockwave and scar response.</summary>
    public void SetBlastResponseQuality(GraphicsQualityPreset preset)
    {
        (_maxWaveBudget, _maxScarBudget, _maxWaveRangeM) = preset switch
        {
            GraphicsQualityPreset.Low => (0, 16, 0.0),
            GraphicsQualityPreset.Medium => (4, 24, 1500.0),
            GraphicsQualityPreset.Ultra => (MaxForestBlastWaves, MaxForestBlastScars, 2500.0),
            _ => (6, MaxForestBlastScars, 2000.0),
        };
        _scarsDirty = true;
    }

    /// <summary>
    /// Enqueues a self-advancing blast shockwave (Sedov-Taylor -&gt; 343 m/s) that radially whips
    /// tree crowns (+3.5..7.0 m) with 1.5..2.5 s damped elastic rebound across all forest LODs.
    /// </summary>
    public void PushForestBlastWave(
        double eastM,
        double northM,
        double altM,
        double equivalentTntKg,
        double maxRadiusM = 0.0,
        ulong seed = 0)
    {
        if (_maxWaveBudget <= 0 || equivalentTntKg <= 0.1)
        {
            return;
        }

        double cube = Math.Cbrt(Math.Max(1.0, equivalentTntKg));
        float maxR = maxRadiusM > 1.0
            ? (float)Math.Clamp(maxRadiusM, 18.0, 420.0)
            : (float)Math.Clamp(18.0 + cube * 28.0, 24.0, 340.0);
        float impulse = (float)Math.Clamp(0.28 + Math.Log10(Math.Max(1.0, equivalentTntKg)) * 0.24, 0.28, 1.0);
        float band = Math.Clamp(16.0f + (float)(cube * 2.6), 18.0f, 48.0f);
        float dur = Math.Clamp((float)DetonationFxModel.ComputeShockArrivalSec(maxR, equivalentTntKg) + 2.2f, 1.8f, 5.5f);

        _blastWaves[_waveCursor] = new ForestWaveSlot
        {
            Active = true,
            EastM = eastM,
            NorthM = northM,
            AltM = altM,
            EquivalentTntKg = equivalentTntKg,
            AgeSec = 0.0f,
            MaxRadiusM = maxR,
            BandWidthM = band,
            PeakImpulse01 = impulse,
            DurationSec = dur,
        };
        _waveCursor = (_waveCursor + 1) % MaxForestBlastWaves;
        _internalWaveCount = Math.Min(MaxForestBlastWaves, _internalWaveCount + 1);
        _blastUniformsZeroed = false;

        if (BlastDestructionFx is not null && CanopyHeightAt(eastM, northM) > 1.5)
        {
            BlastDestructionFx.SpawnForestBlastBurst(
                eastM, northM, altM, Math.Clamp(cube * 3.8, 8.0, 38.0), impulse,
                seed != 0 ? seed : ((ulong)Math.Abs(Math.Round(eastM)) * 0x9E37UL) ^ (ulong)Math.Abs(Math.Round(northM)));
        }
    }

    /// <summary>
    /// Records a permanent blast scar in the 32-slot GPU scar ring buffer: crater-core trees snap
    /// radially outward into fallen logs and fringe trees lean 15°..35°, defoliate, and char.
    /// </summary>
    public void RecordForestBlastScar(
        double eastM,
        double northM,
        double altM,
        double equivalentTntKg,
        double flattenRadiusM = 0.0,
        double stripRadiusM = 0.0,
        float charStrength01 = 1.0f,
        ulong seed = 0)
    {
        if (_maxScarBudget <= 0 || (equivalentTntKg <= 0.1 && flattenRadiusM <= 0.1))
        {
            return;
        }

        double cube = Math.Cbrt(Math.Max(1.0, equivalentTntKg));
        float flatR = flattenRadiusM > 0.2
            ? (float)Math.Clamp(flattenRadiusM, 2.0, 80.0)
            : (float)Math.Clamp(2.2 + cube * 1.95, 3.0, 55.0);
        float stripR = stripRadiusM > flatR * 1.15
            ? (float)Math.Clamp(stripRadiusM, flatR * 1.5, 160.0)
            : Math.Clamp(flatR * 2.45f, flatR + 6.0f, 130.0f);

        ref ForestScarSlot slot = ref _blastScars[_scarCursor];
        if (!slot.Active)
        {
            _activeScarCount = Math.Min(MaxForestBlastScars, _activeScarCount + 1);
        }

        slot = new ForestScarSlot
        {
            Active = true,
            EastM = eastM,
            NorthM = northM,
            AltM = altM,
            FlattenRadiusM = flatR,
            StripRadiusM = stripR,
            CharStrength01 = Math.Clamp(charStrength01, 0.1f, 1.0f),
        };
        _scarCursor = (_scarCursor + 1) % MaxForestBlastScars;
        _scarsDirty = true;
        _blastUniformsZeroed = false;

        if (BlastDestructionFx is not null && CanopyHeightAt(eastM, northM) > 1.5)
        {
            float imp = (float)Math.Clamp(flatR / 22.0f, 0.25f, 1.0f);
            BlastDestructionFx.SpawnForestBlastBurst(
                eastM, northM, altM, stripR * 0.55, imp,
                seed != 0 ? seed : ((ulong)Math.Abs(Math.Round(eastM)) * 0x517CUL) ^ (ulong)Math.Abs(Math.Round(northM)));
        }
    }

    /// <summary>
    /// Steps active forest blast waves, rebases coordinates into <paramref name="origin"/> (supporting
    /// both flat and <c>--globe</c> tangent frames), and pushes uniforms to <c>tree.gdshader</c>,
    /// <c>tree_trunk.gdshader</c>, and <c>tree_impostor.gdshader</c>. Strictly <c>0.00 ms</c> when idle.
    /// </summary>
    public void UpdateForestBlastWaves(
        double dtSec,
        RenderOrigin origin,
        ReadOnlySpan<ForestBlastWaveInput> externalWaves = default)
    {
        if (_assets is null)
        {
            return;
        }

        bool hasAnyWork = _internalWaveCount > 0 || !externalWaves.IsEmpty || _activeScarCount > 0;
        if (!hasAnyWork)
        {
            if (!_blastUniformsZeroed)
            {
                PushZeroBlastUniforms();
                _blastUniformsZeroed = true;
            }
            ActiveBlastWaveCount = 0;
            return;
        }

        float dt = Math.Clamp((float)dtSec, 0.0f, 0.1f);
        bool originChanged = origin.Epoch != _lastBlastOriginEpoch;
        _lastBlastOriginEpoch = origin.Epoch;

        int waveOut = 0;
        int internalAlive = 0;
        int waveCap = Math.Min(_maxWaveBudget, MaxForestBlastWaves);
        double maxRangeSq = _maxWaveRangeM * _maxWaveRangeM;

        for (int i = 0; i < MaxForestBlastWaves; i++)
        {
            ref ForestWaveSlot w = ref _blastWaves[i];
            if (!w.Active) continue;
            w.AgeSec += dt;
            if (w.AgeSec >= w.DurationSec)
            {
                w.Active = false;
                continue;
            }

            internalAlive++;
            if (waveOut >= waveCap) continue;

            double de = w.EastM - _focusEast;
            double dn = w.NorthM - _focusNorth;
            if (_maxWaveRangeM > 0.0 && de * de + dn * dn > maxRangeSq) continue;

            float frontR = (float)Math.Min(
                w.MaxRadiusM + w.BandWidthM * 2.5,
                DetonationFxModel.ComputeFreeAirShockRadiusAt(w.AgeSec, w.EquivalentTntKg));
            float fade = 1.0f - Math.Clamp(w.AgeSec / w.DurationSec, 0.0f, 1.0f);
            float imp = w.PeakImpulse01 * (0.25f + 0.75f * fade);
            Vector3 rp = ToForestRenderPos(w.EastM, w.NorthM, w.AltM, origin);
            _wavePosRadUniform[waveOut] = new Vector4(rp.X, rp.Y, rp.Z, frontR);
            _waveParamsUniform[waveOut] = new Vector4(imp, w.BandWidthM, w.AgeSec * 5.2f, 0.0f);
            waveOut++;
        }
        _internalWaveCount = internalAlive;

        for (int i = 0; i < externalWaves.Length && waveOut < waveCap; i++)
        {
            ref readonly ForestBlastWaveInput ew = ref externalWaves[i];
            if (ew.FrontRadiusM <= 0.2f || ew.ImpulseStrength01 <= 0.001f) continue;
            double de = ew.EpicenterEastM - _focusEast;
            double dn = ew.EpicenterNorthM - _focusNorth;
            if (_maxWaveRangeM > 0.0 && de * de + dn * dn > maxRangeSq) continue;

            Vector3 rp = ToForestRenderPos(ew.EpicenterEastM, ew.EpicenterNorthM, ew.EpicenterAltM, origin);
            _wavePosRadUniform[waveOut] = new Vector4(rp.X, rp.Y, rp.Z, ew.FrontRadiusM);
            _waveParamsUniform[waveOut] = new Vector4(
                Math.Clamp(ew.ImpulseStrength01, 0.0f, 1.25f),
                Math.Max(12.0f, ew.BandWidthM),
                ew.DampingPhaseRad,
                0.0f);
            waveOut++;
        }

        for (int i = waveOut; i < MaxForestBlastWaves; i++)
        {
            _wavePosRadUniform[i] = Vector4.Zero;
            _waveParamsUniform[i] = Vector4.Zero;
        }

        bool wavesChanged = waveOut > 0 || ActiveBlastWaveCount > 0;
        ActiveBlastWaveCount = waveOut;

        int scarOut = 0;
        bool uploadScars = _scarsDirty || (originChanged && _activeScarCount > 0);
        if (uploadScars)
        {
            int scarCap = Math.Min(_maxScarBudget, MaxForestBlastScars);
            for (int i = 0; i < MaxForestBlastScars && scarOut < scarCap; i++)
            {
                ref readonly ForestScarSlot s = ref _blastScars[i];
                if (!s.Active || s.FlattenRadiusM <= 0.01f) continue;
                Vector3 rp = ToForestRenderPos(s.EastM, s.NorthM, s.AltM, origin);
                _scarPosRadUniform[scarOut] = new Vector4(rp.X, rp.Y, rp.Z, s.FlattenRadiusM);
                _scarParamsUniform[scarOut] = new Vector4(s.StripRadiusM, s.CharStrength01, 0.0f, 0.0f);
                scarOut++;
            }

            for (int i = scarOut; i < MaxForestBlastScars; i++)
            {
                _scarPosRadUniform[i] = Vector4.Zero;
                _scarParamsUniform[i] = Vector4.Zero;
            }
            _scarsDirty = false;
        }

        if (wavesChanged || uploadScars)
        {
            ApplyForestBlastUniforms(
                _assets.LeafMaterial, wavesChanged, waveOut, uploadScars, scarOut);
            ApplyForestBlastUniforms(
                _assets.TrunkMaterial, wavesChanged, waveOut, uploadScars, scarOut);
            ApplyForestBlastUniforms(
                _assets.NearImpostorMaterial, wavesChanged, waveOut, uploadScars, scarOut);
            ApplyForestBlastUniforms(
                _assets.MidImpostorMaterial, wavesChanged, waveOut, uploadScars, scarOut);
            ApplyForestBlastUniforms(
                _assets.HedgeImpostorMaterial, wavesChanged, waveOut, uploadScars, scarOut);
            _blastUniformsZeroed = waveOut == 0 && _activeScarCount == 0;
        }
    }

    /// <summary>Clears all active forest blast waves and persistent crater scars.</summary>
    public void ClearForestBlastState()
    {
        Array.Clear(_blastWaves);
        Array.Clear(_blastScars);
        _waveCursor = 0;
        _scarCursor = 0;
        _internalWaveCount = 0;
        _activeScarCount = 0;
        ActiveBlastWaveCount = 0;
        _scarsDirty = false;
        PushZeroBlastUniforms();
        _blastUniformsZeroed = true;
    }

    private Vector3 ToForestRenderPos(double eastM, double northM, double altM, RenderOrigin origin)
    {
        if (Globe is { } globe)
        {
            return globe.Position(new Vec3(eastM, northM, altM));
        }

        return new Vector3((float)(eastM - origin.East), (float)altM, (float)(origin.North - northM));
    }

    private void PushZeroBlastUniforms()
    {
        if (_assets is null) return;
        ZeroMaterialBlastUniforms(_assets.LeafMaterial);
        ZeroMaterialBlastUniforms(_assets.TrunkMaterial);
        ZeroMaterialBlastUniforms(_assets.NearImpostorMaterial);
        ZeroMaterialBlastUniforms(_assets.MidImpostorMaterial);
        ZeroMaterialBlastUniforms(_assets.HedgeImpostorMaterial);
    }

    private static void ZeroMaterialBlastUniforms(ShaderMaterial? mat)
    {
        if (mat is null) return;
        mat.SetShaderParameter(ParamActiveBlastWaves, 0);
        mat.SetShaderParameter(ParamActiveBlastScars, 0);
    }

    private void ApplyForestBlastUniforms(
        ShaderMaterial? mat, bool uploadWaves, int waveCount, bool uploadScars, int scarCount)
    {
        if (mat is null) return;
        if (uploadWaves)
        {
            mat.SetShaderParameter(ParamActiveBlastWaves, waveCount);
            if (waveCount > 0)
            {
                mat.SetShaderParameter(ParamBlastWavePosRad, _wavePosRadUniform);
                mat.SetShaderParameter(ParamBlastWaveParams, _waveParamsUniform);
            }
        }

        if (uploadScars)
        {
            mat.SetShaderParameter(ParamActiveBlastScars, scarCount);
            if (scarCount > 0)
            {
                mat.SetShaderParameter(ParamBlastScars, _scarPosRadUniform);
                mat.SetShaderParameter(ParamBlastScarParams, _scarParamsUniform);
            }
        }
    }
}
