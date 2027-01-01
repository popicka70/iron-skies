using System;
using System.Collections.Generic;
using System.Diagnostics;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.Game;

public sealed partial class AircraftVisual : Node3D
{
    private void BuildNavAndLandingLights(FleetCombatFxModel.AirframeFxBounds fxBounds)
    {
        _navAnchors = ResolveOrCacheNavAnchors(fxBounds);
        _navAnchorsReady = true;

        s_navBulbMaterial ??= new StandardMaterial3D
        {
            VertexColorUseAsAlbedo = true,
            ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            AlbedoColor = Colors.White,
        };

        _navBulbs = new MeshInstance3D
        {
            Name = "AircraftNavBulbs",
            Mesh = BuildNavLightBulbsMesh(in _navAnchors),
            MaterialOverride = s_navBulbMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            VisibilityRangeEnd = 450.0f,
            Visible = false,
        };
        AddChild(_navBulbs);

        Shader? flareShader = ResourceLoader.Load<Shader>("res://assets/shaders/airfield_flare.gdshader");
        if (flareShader is null)
        {
            return;
        }

        EnsureNavHaloQuadMesh();

        var haloMulti = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = 3,
            Mesh = s_navHaloQuadMesh,
        };

        var portPos = new Vector3(_navAnchors.PortPosition.X, _navAnchors.PortPosition.Y, _navAnchors.PortPosition.Z);
        var stbdPos = new Vector3(_navAnchors.StarboardPosition.X, _navAnchors.StarboardPosition.Y, _navAnchors.StarboardPosition.Z);
        var tailPos = new Vector3(_navAnchors.TailPosition.X, _navAnchors.TailPosition.Y, _navAnchors.TailPosition.Z);

        var haloBuf = new float[3 * MultiMeshBulkUpload.StrideTransformColorCustom];
        MultiMeshBulkUpload.WriteTransformColorCustom(
            haloBuf, 0, new Transform3D(Basis.Identity, portPos),
            new Color(
                FleetExhaustAndPropModel.NavPortRedColor.R,
                FleetExhaustAndPropModel.NavPortRedColor.G,
                FleetExhaustAndPropModel.NavPortRedColor.B, 1.0f),
            new Color(_navAnchors.HaloDiameterM, 0.25f, 0.13f, 1.35f));
        MultiMeshBulkUpload.WriteTransformColorCustom(
            haloBuf, 1, new Transform3D(Basis.Identity, stbdPos),
            new Color(
                FleetExhaustAndPropModel.NavStarboardGreenColor.R,
                FleetExhaustAndPropModel.NavStarboardGreenColor.G,
                FleetExhaustAndPropModel.NavStarboardGreenColor.B, 1.0f),
            new Color(_navAnchors.HaloDiameterM, 0.25f, 0.47f, 1.35f));
        MultiMeshBulkUpload.WriteTransformColorCustom(
            haloBuf, 2, new Transform3D(Basis.Identity, tailPos),
            new Color(
                FleetExhaustAndPropModel.NavTailWhiteColor.R,
                FleetExhaustAndPropModel.NavTailWhiteColor.G,
                FleetExhaustAndPropModel.NavTailWhiteColor.B, 1.0f),
            new Color(_navAnchors.HaloDiameterM * 0.72f, 0.25f, 0.79f, 1.00f));
        haloMulti.Buffer = haloBuf;

        _navHaloMaterial = new ShaderMaterial
        {
            Shader = flareShader,
            RenderPriority = 3,
        };
        _navHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        _navHaloMaterial.SetShaderParameter(NavParamFlareTime, 0.0f);
        _navHaloMaterial.SetShaderParameter(NavParamDistanceScaleGain, 0.0034f);
        _navHaloMaterial.SetShaderParameter(NavParamMaxDistanceBoostM, 2.8f);
        _navHaloMaterial.SetShaderParameter(NavParamDistanceAttenuation, 0.00018f);
        _navHaloMaterial.SetShaderParameter(NavParamDirectionalForward, 0.0f);

        _navHalos = new MultiMeshInstance3D
        {
            Name = "AircraftNavHalos",
            Multimesh = haloMulti,
            MaterialOverride = _navHaloMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            VisibilityRangeEnd = 5500.0f,
            VisibilityRangeEndMargin = 300.0f,
            VisibilityRangeFadeMode = GeometryInstance3D.VisibilityRangeFadeModeEnum.Self,
            ExtraCullMargin = 4.0f,
            Visible = false,
        };
        AddChild(_navHalos);

        // Pre-build landing light nodes at aircraft setup (hidden) so enabling landing lights at
        // dusk/approach never allocates SpotLight3D / ShaderMaterial / MultiMesh mid-flight.
        EnsureLandingLightNodes(flareShader);
    }

    private FleetExhaustAndPropModel.NavLightAnchors ResolveOrCacheNavAnchors(
        FleetCombatFxModel.AirframeFxBounds fxBounds)
    {
        if (s_navAnchorsCache.TryGetValue(_aircraftId, out FleetExhaustAndPropModel.NavLightAnchors cached))
        {
            return cached;
        }

        FleetExhaustAndPropModel.Vec3F? measuredPort = null;
        FleetExhaustAndPropModel.Vec3F? measuredStbd = null;
        FleetExhaustAndPropModel.Vec3F? measuredTail = null;
        FleetExhaustAndPropModel.Vec3F? measuredLanding = null;

        if (_model is not null)
        {
            Vector3 portSum = Vector3.Zero; int portCount = 0;
            Vector3 stbdSum = Vector3.Zero; int stbdCount = 0;
            Vector3 tailSum = Vector3.Zero; int tailCount = 0;
            Vector3 landSum = Vector3.Zero; int landCount = 0;

            void AccumulateSurface(Mesh mesh, int surfIdx, Transform3D xform, ref Vector3 sum, ref int count,
                bool filterTailAft = false, bool filterLandingFwd = false)
            {
                Vector3[] verts = MeshReadback.ReadVertices(mesh, surfIdx);
                for (int v = 0; v < verts.Length; v++)
                {
                    Vector3 w = xform * verts[v];
                    if (filterTailAft && (w.Z <= 2.0f || MathF.Abs(w.X) >= 1.2f))
                    {
                        continue;
                    }
                    if (filterLandingFwd && w.Z >= 1.5f)
                    {
                        continue;
                    }
                    sum += w;
                    count++;
                }
            }

            void WalkLensNodes(Node3D node, Transform3D parentXform)
            {
                Transform3D cur = parentXform * node.Transform;
                string name = node.NameText();

                if (name.Equals("NavLensPort", StringComparison.OrdinalIgnoreCase))
                {
                    measuredPort = new FleetExhaustAndPropModel.Vec3F(cur.Origin.X, cur.Origin.Y, cur.Origin.Z);
                }
                else if (name.Equals("NavLensStbd", StringComparison.OrdinalIgnoreCase))
                {
                    measuredStbd = new FleetExhaustAndPropModel.Vec3F(cur.Origin.X, cur.Origin.Y, cur.Origin.Z);
                }
                else if (name.Equals("NavLensTail", StringComparison.OrdinalIgnoreCase))
                {
                    measuredTail = new FleetExhaustAndPropModel.Vec3F(cur.Origin.X, cur.Origin.Y, cur.Origin.Z);
                }

                if (node is MeshInstance3D mi && mi.Mesh is Mesh mesh)
                {
                    int surfCount = mesh.GetSurfaceCount();
                    for (int s = 0; s < surfCount; s++)
                    {
                        string? matName = (mi.GetActiveMaterial(s) ?? mesh.SurfaceGetMaterial(s))?.ResourceName;
                        if (string.Equals(matName, "port_lens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("ExteriorPortLens", StringComparison.OrdinalIgnoreCase))
                        {
                            AccumulateSurface(mesh, s, cur, ref portSum, ref portCount);
                        }
                        else if (string.Equals(matName, "starboard_lens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("ExteriorStarboardLens", StringComparison.OrdinalIgnoreCase))
                        {
                            AccumulateSurface(mesh, s, cur, ref stbdSum, ref stbdCount);
                        }
                        else if (string.Equals(matName, "tail_lens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("ExteriorTailLens", StringComparison.OrdinalIgnoreCase)
                            || name.Equals("NavLightTail", StringComparison.OrdinalIgnoreCase))
                        {
                            AccumulateSurface(mesh, s, cur, ref tailSum, ref tailCount, filterTailAft: true);
                            AccumulateSurface(mesh, s, cur, ref landSum, ref landCount, filterLandingFwd: true);
                        }
                    }
                }

                foreach (Node child in node.GetChildren())
                {
                    if (child is Node3D c3d)
                    {
                        WalkLensNodes(c3d, cur);
                    }
                }
            }

            WalkLensNodes(_model, Transform3D.Identity);

            if (measuredPort is null && portCount > 0)
            {
                Vector3 c = portSum / portCount;
                measuredPort = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
            if (measuredStbd is null && stbdCount > 0)
            {
                Vector3 c = stbdSum / stbdCount;
                measuredStbd = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
            if (measuredTail is null && tailCount > 0)
            {
                Vector3 c = tailSum / tailCount;
                measuredTail = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
            if (landCount > 0)
            {
                Vector3 c = landSum / landCount;
                measuredLanding = new FleetExhaustAndPropModel.Vec3F(c.X, c.Y, c.Z);
            }
        }

        FleetExhaustAndPropModel.NavLightAnchors resolved = FleetExhaustAndPropModel.ResolveNavLightAnchors(
            _aircraftId,
            measuredPort,
            measuredStbd,
            measuredTail,
            measuredLanding,
            boundsWingtipX: fxBounds.WingtipX,
            boundsWingtipY: fxBounds.WingtipY,
            boundsWingtipZ: fxBounds.WingtipZ,
            boundsTailY: fxBounds.MaxY * 0.35f,
            boundsMaxZ: fxBounds.MaxZ,
            boundsMinZ: fxBounds.MinZ);
        s_navAnchorsCache[_aircraftId] = resolved;
        return resolved;
    }

    private void EnsureLandingLightNodes(Shader? preloadedFlareShader = null)
    {
        if (_landingSpotLight is not null || !_navAnchorsReady)
        {
            return;
        }

        var pos = new Vector3(
            _navAnchors.LandingLightPosition.X,
            _navAnchors.LandingLightPosition.Y,
            _navAnchors.LandingLightPosition.Z);

        _landingSpotLight = new SpotLight3D
        {
            Name = "AircraftLandingSpotLight",
            Position = pos,
            RotationDegrees = new Vector3(_navAnchors.LandingLightPitchDeg, 0.0f, 0.0f),
            LightColor = new Color(
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.R,
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.G,
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.B),
            LightEnergy = 0.0f,
            SpotRange = _navAnchors.LandingLightRangeM,
            SpotAttenuation = 1.05f,
            SpotAngle = _navAnchors.LandingLightAngleDeg,
            SpotAngleAttenuation = 1.45f,
            ShadowEnabled = false,
            Visible = false,
        };
        AddChild(_landingSpotLight);

        Shader? flareShader = preloadedFlareShader ?? ResourceLoader.Load<Shader>("res://assets/shaders/airfield_flare.gdshader");
        if (flareShader is null)
        {
            return;
        }

        EnsureNavHaloQuadMesh();

        var lensMulti = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseColors = true,
            UseCustomData = true,
            InstanceCount = 1,
            Mesh = s_navHaloQuadMesh,
        };
        var lensBuf = new float[MultiMeshBulkUpload.StrideTransformColorCustom];
        MultiMeshBulkUpload.WriteTransformColorCustom(
            lensBuf, 0,
            new Transform3D(Basis.Identity, pos + new Vector3(0.0f, 0.0f, -0.06f)),
            new Color(
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.R,
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.G,
                FleetExhaustAndPropModel.LandingLightWarmWhiteColor.B, 1.0f),
            new Color(_navAnchors.HaloDiameterM * 1.45f, 0.25f, 0.31f, 1.75f));
        lensMulti.Buffer = lensBuf;

        _landingHaloMaterial = new ShaderMaterial
        {
            Shader = flareShader,
            RenderPriority = 3,
        };
        _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        _landingHaloMaterial.SetShaderParameter(NavParamFlareTime, 0.0f);
        _landingHaloMaterial.SetShaderParameter(NavParamDistanceScaleGain, 0.0040f);
        _landingHaloMaterial.SetShaderParameter(NavParamMaxDistanceBoostM, 3.6f);
        _landingHaloMaterial.SetShaderParameter(NavParamDistanceAttenuation, 0.00016f);
        _landingHaloMaterial.SetShaderParameter(NavParamDirectionalForward, 1.0f);

        _landingLensHalo = new MultiMeshInstance3D
        {
            Name = "AircraftLandingLensHalo",
            Multimesh = lensMulti,
            MaterialOverride = _landingHaloMaterial,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            VisibilityRangeEnd = 4500.0f,
            ExtraCullMargin = 4.0f,
            Visible = false,
        };
        AddChild(_landingLensHalo);
    }

    private void UpdateNavAndLandingLights(double gearPosition, double delta)
    {
        if (!_navAnchorsReady)
        {
            return;
        }

        float sunElev = SkyAtmosphereModel.Current.SunElevationDegrees;
        FleetExhaustAndPropModel.NavAndLandingLightState state = _electricalFailed
            ? default
            : FleetExhaustAndPropModel.EvaluateNavAndLandingLights(sunElev, gearPosition, _isPlayerAircraft);

        if (!state.NavVisible && !state.LandingLightVisible)
        {
            if (_lastNavIntensity != 0.0f || _lastLandingFactor != 0.0f)
            {
                _lastNavIntensity = 0.0f;
                _lastLandingFactor = 0.0f;
                if (_navBulbs is not null) _navBulbs.Visible = false;
                if (_navHalos is not null) _navHalos.Visible = false;
                if (_navHaloMaterial is not null) _navHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
                if (_landingSpotLight is not null)
                {
                    _landingSpotLight.Visible = false;
                    _landingSpotLight.LightEnergy = 0.0f;
                }
                if (_landingLensHalo is not null) _landingLensHalo.Visible = false;
                if (_landingHaloMaterial is not null) _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
            }
            return;
        }

        _navLightTime = (_navLightTime + (float)delta) % 1000.0f;

        if (state.NavVisible)
        {
            if (_navBulbs is not null && !_navBulbs.Visible) _navBulbs.Visible = true;
            if (_navHalos is not null && !_navHalos.Visible) _navHalos.Visible = true;
            if (_navHaloMaterial is not null)
            {
                _navHaloMaterial.SetShaderParameter(NavParamFlareTime, _navLightTime);
                if (MathF.Abs(state.NavIntensity - _lastNavIntensity) > 1e-4f)
                {
                    _lastNavIntensity = state.NavIntensity;
                    _navHaloMaterial.SetShaderParameter(NavParamNightFactor, state.NavIntensity);
                }
            }
        }
        else if (_lastNavIntensity != 0.0f)
        {
            _lastNavIntensity = 0.0f;
            if (_navBulbs is not null) _navBulbs.Visible = false;
            if (_navHalos is not null) _navHalos.Visible = false;
            if (_navHaloMaterial is not null) _navHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        }

        if (state.LandingLightVisible)
        {
            EnsureLandingLightNodes();
            if (_landingSpotLight is not null)
            {
                if (!_landingSpotLight.Visible) _landingSpotLight.Visible = true;
                if (MathF.Abs(state.LandingLightFactor - _lastLandingFactor) > 1e-4f)
                {
                    _landingSpotLight.LightEnergy = state.LandingSpotEnergy;
                }
            }
            if (_landingLensHalo is not null && !_landingLensHalo.Visible)
            {
                _landingLensHalo.Visible = true;
            }
            if (_landingHaloMaterial is not null)
            {
                _landingHaloMaterial.SetShaderParameter(NavParamFlareTime, _navLightTime);
                if (MathF.Abs(state.LandingLightFactor - _lastLandingFactor) > 1e-4f)
                {
                    _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, state.LandingLightFactor);
                }
            }
            _lastLandingFactor = state.LandingLightFactor;
        }
        else if (_lastLandingFactor != 0.0f)
        {
            _lastLandingFactor = 0.0f;
            if (_landingSpotLight is not null)
            {
                _landingSpotLight.Visible = false;
                _landingSpotLight.LightEnergy = 0.0f;
            }
            if (_landingLensHalo is not null) _landingLensHalo.Visible = false;
            if (_landingHaloMaterial is not null) _landingHaloMaterial.SetShaderParameter(NavParamNightFactor, 0.0f);
        }
    }

    private static void EnsureNavHaloQuadMesh()
    {
        if (s_navHaloQuadMesh is not null)
        {
            return;
        }

        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        Vector3 n = new(0.0f, 0.0f, 1.0f);

        void Emit(float x, float y, float u, float v)
        {
            st.SetNormal(n);
            st.SetUV(new Vector2(u, v));
            st.AddVertex(new Vector3(x, y, 0.0f));
        }

        Emit(-0.5f, -0.5f, 0.0f, 1.0f);
        Emit(0.5f, -0.5f, 1.0f, 1.0f);
        Emit(0.5f, 0.5f, 1.0f, 0.0f);
        Emit(-0.5f, -0.5f, 0.0f, 1.0f);
        Emit(0.5f, 0.5f, 1.0f, 0.0f);
        Emit(-0.5f, 0.5f, 0.0f, 0.0f);

        s_navHaloQuadMesh = st.Commit();
    }

    private static ArrayMesh BuildNavLightBulbsMesh(in FleetExhaustAndPropModel.NavLightAnchors anchors)
    {
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        AddBulbSphere(st,
            new Vector3(anchors.PortPosition.X, anchors.PortPosition.Y, anchors.PortPosition.Z),
            anchors.BulbRadiusM,
            new Color(1.00f, 0.16f, 0.10f, 1.0f));
        AddBulbSphere(st,
            new Vector3(anchors.StarboardPosition.X, anchors.StarboardPosition.Y, anchors.StarboardPosition.Z),
            anchors.BulbRadiusM,
            new Color(0.16f, 1.00f, 0.42f, 1.0f));
        AddBulbSphere(st,
            new Vector3(anchors.TailPosition.X, anchors.TailPosition.Y, anchors.TailPosition.Z),
            anchors.BulbRadiusM * 0.88f,
            new Color(1.00f, 0.97f, 0.88f, 1.0f));

        return st.Commit();
    }

    private static void AddBulbSphere(SurfaceTool st, Vector3 center, float radius, Color color)
    {
        const int rings = 5;
        const int sectors = 8;
        for (int r = 0; r < rings; r++)
        {
            float phi0 = MathF.PI * r / rings;
            float phi1 = MathF.PI * (r + 1) / rings;
            float y0 = MathF.Cos(phi0), sr0 = MathF.Sin(phi0);
            float y1 = MathF.Cos(phi1), sr1 = MathF.Sin(phi1);

            for (int s = 0; s < sectors; s++)
            {
                float th0 = MathF.Tau * s / sectors;
                float th1 = MathF.Tau * (s + 1) / sectors;
                float c0 = MathF.Cos(th0), s0 = MathF.Sin(th0);
                float c1 = MathF.Cos(th1), s1 = MathF.Sin(th1);

                Vector3 n00 = new(sr0 * c0, y0, sr0 * s0);
                Vector3 n10 = new(sr1 * c0, y1, sr1 * s0);
                Vector3 n11 = new(sr1 * c1, y1, sr1 * s1);
                Vector3 n01 = new(sr0 * c1, y0, sr0 * s1);

                void Emit(Vector3 n)
                {
                    st.SetNormal(n);
                    st.SetColor(color);
                    st.AddVertex(center + n * radius);
                }

                Emit(n00);
                Emit(n10);
                Emit(n11);
                Emit(n00);
                Emit(n11);
                Emit(n01);
            }
        }
    }

}
