using System;
using System.Runtime.InteropServices;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

public sealed partial class VolumetricCloudsCompositorEffect
{
    private Transform3D ComputeCurrentToPreviousTransform(in VolumetricCloudFrameState state)
    {
        if (state.RenderOriginEpoch == _prevOriginEpoch)
        {
            return Transform3D.Identity;
        }

        if (state.HasGlobeFrame && _prevHasGlobeFrame)
        {
            GlobeGeodesy.Frame cur = state.GlobeFrame;
            GlobeGeodesy.Frame prev = _prevGlobeFrame;
            // Transform a point P_cur in current render space -> ECEF -> previous render space
            Basis basis = new(
                SimBridge.ToGodot(prev.ToLocalVector(cur.East)),
                SimBridge.ToGodot(prev.ToLocalVector(cur.Up)),
                SimBridge.ToGodot(prev.ToLocalVector(-cur.North)));
            Vector3 origin = SimBridge.ToGodot(prev.ToLocal(cur.Origin));
            return new Transform3D(basis, origin);
        }

        // Flat floating-origin shift: renderX = absE - originE, renderZ = -(absN - originN)
        float dX = (float)(state.RenderOriginEastM - _prevOriginEastM);
        float dZ = (float)-(state.RenderOriginNorthM - _prevOriginNorthM);
        return new Transform3D(Basis.Identity, new Vector3(dX, 0.0f, dZ));
    }

    private void PackUniformBuffer(
        in VolumetricCloudFrameState state,
        in VolumetricCloudQualityConfig qualityCfg,
        in VolumetricCloudShadowParams shadowParams,
        in Projection proj,
        in Projection invProj,
        in Transform3D camTransform,
        in Projection prevVpInCurSpace,
        Vector2I fullSize,
        Vector2I lowSize,
        bool resetHistory,
        int bayerX,
        int bayerY,
        out double curLowAdvEastM,
        out double curLowAdvNorthM)
    {
        Span<float> f = MemoryMarshal.Cast<byte, float>(_uboBytes.AsSpan());
        Span<int> iv = MemoryMarshal.Cast<byte, int>(_uboBytes.AsSpan());
        int o = 0;

        WriteMat4(f, ref o, in invProj);
        WriteMat4(f, ref o, new Projection(camTransform));
        WriteMat4(f, ref o, in prevVpInCurSpace);

        // cam_pos_and_alt
        f[o++] = camTransform.Origin.X;
        f[o++] = camTransform.Origin.Y;
        f[o++] = camTransform.Origin.Z;
        f[o++] = (float)state.CameraAltitudeMslM;

        // sun_dir_and_energy: pass UN-DIMMED solar energy above the cloud tops!
        // The sun shining onto cloud crowns is never attenuated by the clouds themselves;
        // internal cloud self-shadowing (tau_sun) dims the undersides physically.
        SkyAtmosphereState clearSolar = SkyAtmosphereModel.Evaluate(state.Atmosphere.SunElevationDegrees);
        if (state.Atmosphere.Physical)
        {
            LinearRgb sun = state.SunAtClouds;
            clearSolar = clearSolar with
            {
                DirectionalLightEnergy = (float)sun.Max,
                DirectionalLightColor = PhysicalAtmosphere.ToSrgb(sun * (1.0 / Math.Max(sun.Max, 1.0e-9))),
            };
        }

        f[o++] = state.SunDirection.X;
        f[o++] = state.SunDirection.Y;
        f[o++] = state.SunDirection.Z;
        f[o++] = clearSolar.DirectionalLightEnergy;

        // Convert sRGB atmosphere palette to Linear HDR to match Forward+ render target!
        Color sunLin = ToLinear(clearSolar.DirectionalLightColor);
        Color skyTopLin = ToLinear(state.Atmosphere.SkyTopColor);
        Color skyHorLin = ToLinear(state.Atmosphere.SkyHorizonColor);
        Color skySolLin = ToLinear(state.Atmosphere.SkySolarHorizonColor);
        Color skyAntiLin = ToLinear(state.Atmosphere.SkyAntiSolarHorizonColor);
        Color fogLin = ToLinear(state.Atmosphere.FogLightColor);
        Color groundLin = ToLinear(state.Atmosphere.GroundHorizonColor);

        // sun_color_and_elev
        f[o++] = sunLin.R;
        f[o++] = sunLin.G;
        f[o++] = sunLin.B;
        f[o++] = state.Atmosphere.SunElevationDegrees;

        // sky_top_and_lowsun
        f[o++] = skyTopLin.R;
        f[o++] = skyTopLin.G;
        f[o++] = skyTopLin.B;
        f[o++] = state.Atmosphere.LowSunFactor;

        // sky_horizon_and_night
        f[o++] = skyHorLin.R;
        f[o++] = skyHorLin.G;
        f[o++] = skyHorLin.B;
        f[o++] = state.Atmosphere.NightFactor;

        // sky_solar_and_overcast
        f[o++] = skySolLin.R;
        f[o++] = skySolLin.G;
        f[o++] = skySolLin.B;
        f[o++] = state.Atmosphere.OvercastFactor;

        // sky_antisolar_and_flash
        f[o++] = skyAntiLin.R;
        f[o++] = skyAntiLin.G;
        f[o++] = skyAntiLin.B;
        f[o++] = state.Atmosphere.LightningFlash;

        // fog_color_and_outer
        f[o++] = fogLin.R;
        f[o++] = fogLin.G;
        f[o++] = fogLin.B;
        f[o++] = (float)state.OuterRangeMeters;

        // ground_color_and_snow
        f[o++] = groundLin.R;
        f[o++] = groundLin.G;
        f[o++] = groundLin.B;
        f[o++] = (float)state.SnowBias;

        // moon_dir_and_silver
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonDirX : 0.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonDirY : 1.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonDirZ : 0.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.MoonSilverStrength : 0.0f;

        // aurora_and_lightning
        f[o++] = state.NightLighting.Active ? state.NightLighting.AuroraCloudGlow : 0.0f;
        f[o++] = state.NightLighting.Active ? state.NightLighting.LightningCoreGlow : 0.0f;
        f[o++] = (float)(state.SimTimeSec % 86_400.0);
        f[o++] = state.GlobalMaxTopMslM;

        // Wrapped double-precision origin-relative advection offsets (rebase-invariant!)
        CloudDrift adv = state.Drift.RelativeTo(state.RenderOriginEastM, state.RenderOriginNorthM);
        curLowAdvEastM = state.Drift.LowEastM;
        curLowAdvNorthM = state.Drift.LowNorthM;

        // adv_low_mid
        f[o++] = (float)adv.LowEastM;
        f[o++] = (float)adv.LowNorthM;
        f[o++] = (float)adv.MidEastM;
        f[o++] = (float)adv.MidNorthM;

        // adv_high_and_wf_center (zw: centre of the far cloud map)
        f[o++] = (float)adv.HighEastM;
        f[o++] = (float)adv.HighNorthM;
        f[o++] = state.FarCenterM.X;
        f[o++] = state.FarCenterM.Y;

        // shell_bounds (z: east centre of the near cloud map)
        f[o++] = state.GlobalMinBaseMslM;
        f[o++] = state.GlobalMaxTopMslM;
        f[o++] = state.NearCenterM.X;
        f[o++] = state.HighAltitudeM;

        // screen_and_fog
        f[o++] = fullSize.X;
        f[o++] = fullSize.Y;
        f[o++] = lowSize.X;
        f[o++] = lowSize.Y;

        // fog_params (x: distance of the last haze column, y: share of gas light with a phase)
        f[o++] = (float)AtmosphereFrame.AirMaxM;
        f[o++] = PhysicalAtmosphere.GasPhaseShare;
        f[o++] = 0.0f;
        f[o++] = 0.0f;

        // frame_and_quality (ivec4)
        iv[o++] = _frameIndex;
        iv[o++] = qualityCfg.CheckerboardSize;
        iv[o++] = qualityCfg.PrimarySteps;
        iv[o++] = qualityCfg.LightSteps;

        // flags_and_bayer (ivec4)
        iv[o++] = resetHistory ? 1 : 0;
        iv[o++] = bayerX;
        iv[o++] = bayerY;
        iv[o++] = 0;

        // shadow_params (vec4: center_rel_east, center_rel_north, extent_m, dim)
        f[o++] = (float)shadowParams.CenterRelEastM;
        f[o++] = (float)shadowParams.CenterRelNorthM;
        f[o++] = (float)(shadowParams.ExtentMeters > 0.0
            ? shadowParams.ExtentMeters
            : VolumetricCloudModel.ShadowMapExtentMeters);
        f[o++] = shadowParams.Resolution > 0
            ? shadowParams.Resolution
            : VolumetricCloudModel.ShadowMapHighResolution;

        // adv_delta_and_cone (vec4: dLowAdvEastM, dLowAdvNorthM, pixelConeAngleRad, north centre of the near cloud map)
        float dAdvE = 0.0f;
        float dAdvN = 0.0f;
        if (!resetHistory && _hasPrevAdv)
        {
            dAdvE = (float)(curLowAdvEastM - _prevLowAdvEastM);
            dAdvN = (float)(curLowAdvNorthM - _prevLowAdvNorthM);
        }
        float pixelConeAngleRad = 2.0f / (MathF.Max(MathF.Abs(proj.Y.Y), 0.1f) * MathF.Max(lowSize.Y, 1));
        f[o++] = dAdvE;
        f[o++] = dAdvN;
        f[o++] = pixelConeAngleRad;
        f[o++] = state.NearCenterM.Y;
    }

    /// <summary>
    /// Loads and mixes the cloud maps and writes their place and height range into the frame state.
    /// False when nothing within the maps has cloud.
    /// </summary>
    private bool RefreshMaps(ref VolumetricCloudFrameState state, out bool changed)
    {
        lock (_maps.Gate)
        {
            changed = _mapTextures!.Refresh(_maps, state.SimTimeSec);
            if (!_maps.HasClouds)
            {
                return false;
            }

            state.NearCenterM = Relative(_maps.Near!.To, in state);
            state.FarCenterM = Relative(_maps.Far!.To, in state);
            (state.GlobalMinBaseMslM, state.GlobalMaxTopMslM) = _maps.Bounds();
            return true;
        }

        static Vector2 Relative(in CloudMapSlice slice, in VolumetricCloudFrameState state) => new(
            (float)(slice.CenterEastM - state.GridOriginEastM), (float)(slice.CenterNorthM - state.GridOriginNorthM));
    }

    private void StopRendering()
    {
        _hasPrevFrame = false;
        _hasPrevAdv = false;
        _activeCloudsRendered = false;
        _shadowMapActive = false;
    }

    private static double ResolveCameraAltitudeMsl(
        Vector3 camRenderPos,
        GlobeRender? globe,
        double fallbackAltMsl)
    {
        if (globe is not null)
        {
            Vec3 grid = globe.GridPosition(camRenderPos);
            if (double.IsFinite(grid.Z))
            {
                return grid.Z;
            }
        }

        return double.IsFinite(camRenderPos.Y) ? camRenderPos.Y : fallbackAltMsl;
    }

    private static Projection AlignVulkanProjectionY(Projection proj)
    {
        // Godot's Projection uses OpenGL-style +Y up in NDC (Y.Y > 0), whereas Vulkan
        // RenderSceneBuffersRD texture row 0 is screen TOP (uv.y = 0 -> ndc.y = -1).
        // Flipping row 1 aligns clip/NDC directly with RenderSceneBuffersRD texture UVs.
        if (proj.Y.Y > 0.0f)
        {
            proj.X = new Vector4(proj.X.X, -proj.X.Y, proj.X.Z, proj.X.W);
            proj.Y = new Vector4(proj.Y.X, -proj.Y.Y, proj.Y.Z, proj.Y.W);
            proj.Z = new Vector4(proj.Z.X, -proj.Z.Y, proj.Z.Z, proj.Z.W);
            proj.W = new Vector4(proj.W.X, -proj.W.Y, proj.W.Z, proj.W.W);
        }

        return proj;
    }

    private static void WriteMat4(Span<float> dst, ref int offset, in Projection m)
    {
        dst[offset++] = m.X.X; dst[offset++] = m.X.Y; dst[offset++] = m.X.Z; dst[offset++] = m.X.W;
        dst[offset++] = m.Y.X; dst[offset++] = m.Y.Y; dst[offset++] = m.Y.Z; dst[offset++] = m.Y.W;
        dst[offset++] = m.Z.X; dst[offset++] = m.Z.Y; dst[offset++] = m.Z.Z; dst[offset++] = m.Z.W;
        dst[offset++] = m.W.X; dst[offset++] = m.W.Y; dst[offset++] = m.W.Z; dst[offset++] = m.W.W;
    }

    private static Color ToLinear(Rgb rgb) =>
        new Color(rgb.R, rgb.G, rgb.B, 1.0f).SrgbToLinear();
}
