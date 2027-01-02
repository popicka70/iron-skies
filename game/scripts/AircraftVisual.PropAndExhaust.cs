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
    private static float GetPropellerRadius(string aircraftId) => aircraftId switch
    {
        "hurricane-mk2b" => 1.64f,
        "la5fn" => 1.55f,
        "la7" => 1.55f,
        "yak1" => 1.50f,
        "yak9" => 1.50f,
        "il2m3" => 1.80f,
        "spitfire-mk2a" => 1.64f,
        "bf109-f2" => 1.50f,
        "yak3" => 1.50f,
        "i16" => 1.15f,
        "bf109-g6" => 1.54f,
        "bf109-k4" => 1.52f,
        "ju87d" => 1.703f,
        "hs129" => 1.286f,
        "po2" => 1.177f,
        "fokker-dr1" => 1.180f,
        "albatros-dva" => 1.148f,
        "nieuport-17" => 1.187f,
        "sopwith-triplane" => 1.282f,
        "sopwith-camel" => 1.302f,
        "ju88-a4" => 1.70f,
        "c47" => 1.7525f,
        "b26b" => 2.055f,
        "b25j" => 1.92f,
        "a20g" => 1.755f,
        "b17g" => 1.765f,
        "b24j" => 1.765f,
        "lancaster-b1" => 1.98f,
        "halifax-b3" => 1.98f,
        "wellington-bx" => 1.78f,
        "pe2" => 1.564f,
        "il4" => 1.700f,
        "tu2" => 1.900f,
        "mosquito-fb6" => 1.905f,
        "he111-h16" => 1.75f,
        "he177" => 2.25f,
        "bf110-g4" => 1.70f,
        "ju52-3m" => 1.45f,
        "p51d-25" => 1.70f,
        "fw190-a8" => 1.65f,
        "fw190-d9" => 1.75f,
        "p47b" => 1.855f,
        "p47d-25" => 1.855f,
        "typhoon-1b" => 2.135f,
        "tempest-v" => 2.135f,
        "spitfire-mk14" => 1.59f,
        "spitfire-mk9" => 1.642f,
        "ar234-b2" => 0.0f,
        "ho229-v3" => 0.0f,
        "me163-b1a" => 0.0f,
        "me262-a1a" => 0.0f,
        "p38j" => 1.755f,
        "p39q" => 1.771f,
        "a6m2" => 1.450f,
        "a6m5" => 1.525f,
        "d3a1" => 1.550f,
        "g4m1" => 1.700f,
        "cr42" => 1.450f,
        "ki43" => 1.450f,
        "mc202" => 1.525f,
        "sm79" => 1.600f,
        _ => 1.65f,
    };

    private Vector3 GetLocalPositionInVisual(Node3D node)
    {
        Transform3D xform = node.Transform;
        Node? parent = node.GetParent();
        while (parent is Node3D p3d && p3d != this)
        {
            xform = p3d.Transform * xform;
            parent = p3d.GetParent();
        }
        return xform.Origin;
    }

    private FleetCombatFxModel.AirframeFxBounds ComputeOrGetFxBounds()
    {
        if (s_fxBoundsCache.TryGetValue(_aircraftId, out FleetCombatFxModel.AirframeFxBounds cached))
        {
            return cached;
        }

        if (_model is null)
        {
            return default;
        }

        float minX = float.PositiveInfinity, maxX = float.NegativeInfinity;
        float minY = float.PositiveInfinity, maxY = float.NegativeInfinity;
        float minZ = float.PositiveInfinity, maxZ = float.NegativeInfinity;
        float tipX = 0.0f, tipY = 0.0f, tipZ = 0.0f;

        void Walk(Node3D node, Transform3D parentXform)
        {
            string nName = node.NameText();
            if (nName.StartsWith("PropDisc_", StringComparison.Ordinal)
                || nName.StartsWith("Gear", StringComparison.Ordinal)
                || nName.StartsWith("Needle", StringComparison.Ordinal)
                || nName.Equals("CockpitInterior", StringComparison.Ordinal))
            {
                return;
            }

            Transform3D cur = parentXform * node.Transform;
            if (node is MeshInstance3D mi && mi.Mesh is Mesh mesh)
            {
                int surfCount = mesh.GetSurfaceCount();
                for (int s = 0; s < surfCount; s++)
                {
                    Vector3[] verts = MeshReadback.ReadVertices(mesh, s);
                    for (int v = 0; v < verts.Length; v++)
                    {
                        Vector3 w = cur * verts[v];
                        if (w.X < minX) minX = w.X;
                        if (w.X > maxX) maxX = w.X;
                        if (w.Y < minY) minY = w.Y;
                        if (w.Y > maxY) maxY = w.Y;
                        if (w.Z < minZ) minZ = w.Z;
                        if (w.Z > maxZ) maxZ = w.Z;

                        if (w.X > tipX + 0.06f)
                        {
                            tipX = w.X;
                            tipY = w.Y;
                            tipZ = w.Z;
                        }
                        else if (w.X >= tipX - 0.06f && w.Z > tipZ)
                        {
                            tipX = MathF.Max(tipX, w.X);
                            tipY = w.Y;
                            tipZ = w.Z;
                        }
                    }
                }
            }

            foreach (Node child in node.GetChildren())
            {
                if (child is Node3D c3d)
                {
                    Walk(c3d, cur);
                }
            }
        }

        Walk(_model, Transform3D.Identity);
        if (!float.IsFinite(minX) || tipX <= 0.5f)
        {
            return default;
        }

        var measured = new FleetCombatFxModel.AirframeFxBounds(
            minX, maxX, minY, maxY, minZ, maxZ, tipX, tipY, tipZ);
        s_fxBoundsCache[_aircraftId] = measured;
        return measured;
    }

    private float GetOrMeasurePropellerBladeRadius()
    {
        if (!s_bladeRadiusCache.TryGetValue(_aircraftId, out float radius))
        {
            radius = MeasurePropellerBladeRadius(_propellers[0]);
            s_bladeRadiusCache[_aircraftId] = radius;
        }

        return radius;
    }

    private static float MeasurePropellerBladeRadius(Node3D propeller)
    {
        float maxR = 0.0f;
        foreach (Node child in propeller.GetChildren())
        {
            if (child is not MeshInstance3D mi || mi.Mesh is not Mesh mesh)
            {
                continue;
            }
            if (!FleetExhaustAndPropModel.IsPropellerBladeNodeName(mi.NameText()))
            {
                continue;
            }
            Transform3D xform = mi.Transform;
            int surfCount = mesh.GetSurfaceCount();
            for (int s = 0; s < surfCount; s++)
            {
                Vector3[] verts = MeshReadback.ReadVertices(mesh, s);
                for (int v = 0; v < verts.Length; v++)
                {
                    Vector3 p = xform * verts[v];
                    float r = Mathf.Sqrt(p.X * p.X + p.Y * p.Y);
                    if (r > maxR)
                    {
                        maxR = r;
                    }
                }
            }
        }
        return maxR;
    }

    private void BuildPropDisc()
    {
        if (_isJet)
        {
            return;
        }
        float radius = GetPropellerRadius(_aircraftId);

        if (_useShowcasePropBlur && _propBlurProfile.Enabled)
        {
            float measured = _aircraftId == "spitfire-mk9" || _propellers.Count == 0
                ? 0.0f
                : GetOrMeasurePropellerBladeRadius();
            float discRadius = FleetExhaustAndPropModel.ResolveDiscRadius(_aircraftId, measured);
            if (discRadius > 0.0f)
            {
                BuildShowcasePropDisc(discRadius);
                return;
            }
        }

        foreach (Node3D propeller in _propellers)
        {
            var disc = new MeshInstance3D
            {
                Name = $"PropDisc_{propeller.Name}",
                Mesh = new CylinderMesh
                {
                    TopRadius = radius,
                    BottomRadius = radius,
                    Height = 0.01f,
                    RadialSegments = 32,
                },
                Position = propeller.Position,
                RotationDegrees = new Vector3(90.0f, 0.0f, 0.0f),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
            };
            disc.MaterialOverride = new StandardMaterial3D
            {
                AlbedoColor = new Color(0.10f, 0.10f, 0.10f, 0.09f),
                Transparency = BaseMaterial3D.TransparencyEnum.Alpha,
                ShadingMode = BaseMaterial3D.ShadingModeEnum.Unshaded,
            };
            _model?.AddChild(disc);
            _propDiscs.Add(disc);
        }
    }

    private void BuildShowcasePropDisc(float radius)
    {
        Shader? shader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_prop_blur.gdshader");
        if (shader is null)
        {
            GD.PushWarning("[art] spitfire_prop_blur.gdshader missing; falling back to default prop disc");
            _useShowcasePropBlur = false;
            BuildPropDisc();
            return;
        }

        ArrayMesh discMesh = BuildShowcasePropBlurMesh(radius);
        bool isSpitfire = _aircraftId == "spitfire-mk9";
        Vector3 bladeZOffset = new(0.0f, 0.0f, _propBlurProfile.BladeZOffsetM);

        for (int i = 0; i < _propellers.Count; i++)
        {
            Node3D propeller = _propellers[i];
            float initialPhase = FleetExhaustAndPropModel.GetInitialPhaseRad(_aircraftId, i);
            var material = new ShaderMaterial
            {
                Shader = shader,
                RenderPriority = 2,
            };
            material.SetShaderParameter(PropBlurRpmNorm, 0.0f);
            material.SetShaderParameter(PropBlurSpinPhase, initialPhase);
            material.SetShaderParameter(PropBlurCockpitView, _cockpitView ? 1.0f : 0.0f);
            if (!isSpitfire)
            {
                material.SetShaderParameter(PropBlurBladeCount, (float)_propBlurProfile.BladeCount);
                material.SetShaderParameter(PropBlurInnerRadius, _propBlurProfile.InnerRadiusFrac);
                material.SetShaderParameter(PropBlurBladeColor, new Vector3(
                    _propBlurProfile.BladeColor.R,
                    _propBlurProfile.BladeColor.G,
                    _propBlurProfile.BladeColor.B));
                material.SetShaderParameter(PropBlurTipColor, new Vector3(
                    _propBlurProfile.TipColor.R,
                    _propBlurProfile.TipColor.G,
                    _propBlurProfile.TipColor.B));
                material.SetShaderParameter(PropBlurTipBandStrength, _propBlurProfile.TipBandStrength);
            }

            var disc = new MeshInstance3D
            {
                Name = $"PropDisc_{propeller.Name}",
                Mesh = discMesh,
                Position = propeller.Position + bladeZOffset,
                RotationDegrees = Vector3.Zero,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                Visible = false,
                MaterialOverride = material,
            };
            _model?.AddChild(disc);
            _propDiscs.Add(disc);
            _propBlurMaterials.Add(material);
            _propBlurPhases.Add(initialPhase);
        }
    }

    private static ArrayMesh BuildShowcasePropBlurMesh(float radius)
    {
        // Three parallel XY quads spanning the Rotol blade's swept axial thickness
        // so the prop blur has depth at oblique/profile angles without extra draw calls.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        float[] zOffsets = { -0.042f, 0.0f, 0.042f };
        float[] sliceIds = { 0.0f, 0.5f, 1.0f };
        for (int s = 0; s < zOffsets.Length; s++)
        {
            float z = zOffsets[s];
            var col = new Color(sliceIds[s], 0.0f, 0.0f, 1.0f);
            var n = new Vector3(0.0f, 0.0f, -1.0f);

            Vector3 v0 = new(-radius, -radius, z);
            Vector3 v1 = new(radius, -radius, z);
            Vector3 v2 = new(radius, radius, z);
            Vector3 v3 = new(-radius, radius, z);

            Vector2 uv0 = new(0.0f, 0.0f);
            Vector2 uv1 = new(1.0f, 0.0f);
            Vector2 uv2 = new(1.0f, 1.0f);
            Vector2 uv3 = new(0.0f, 1.0f);

            void Emit(Vector3 v, Vector2 uv)
            {
                st.SetNormal(n);
                st.SetColor(col);
                st.SetUV(uv);
                st.AddVertex(v);
            }

            Emit(v0, uv0);
            Emit(v1, uv1);
            Emit(v2, uv2);
            Emit(v0, uv0);
            Emit(v2, uv2);
            Emit(v3, uv3);
        }
        return st.Commit();
    }

    private void BuildShowcaseExhaust()
    {
        if (!_useShowcaseExhaust || !_exhaustProfile.Enabled)
        {
            return;
        }

        Span<FleetExhaustAndPropModel.Vec3F> propPositions = stackalloc FleetExhaustAndPropModel.Vec3F[FleetExhaustAndPropModel.MaxEngines];
        int propCount = Math.Min(_propellers.Count, FleetExhaustAndPropModel.MaxEngines);
        for (int i = 0; i < propCount; i++)
        {
            Vector3 p = GetLocalPositionInVisual(_propellers[i]);
            propPositions[i] = new FleetExhaustAndPropModel.Vec3F(p.X, p.Y, p.Z);
        }

        Span<FleetExhaustAndPropModel.ExhaustEmitter> emitters =
            stackalloc FleetExhaustAndPropModel.ExhaustEmitter[FleetExhaustAndPropModel.MaxEmittersPerAircraft];
        int emitterCount = FleetExhaustAndPropModel.GenerateExhaustEmitters(
            _aircraftId, propPositions[..propCount], emitters);
        if (emitterCount <= 0)
        {
            return;
        }

        bool isSpitfire = _aircraftId == "spitfire-mk9";
        ReadOnlySpan<FleetExhaustAndPropModel.ExhaustEmitter> activeEmitters = emitters[..emitterCount];

        Shader? plumeShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_exhaust.gdshader");
        if (plumeShader is not null)
        {
            _exhaustPlumeMaterial = new ShaderMaterial
            {
                Shader = plumeShader,
                RenderPriority = 1,
            };
            _exhaustPlumeMaterial.SetShaderParameter(ExhaustPowerNorm, 0.0f);
            _exhaustPlumeMaterial.SetShaderParameter(ExhaustDuskFactor, 0.0f);
            _exhaustPlumeMaterial.SetShaderParameter(ExhaustTimeParam, 0.0f);
            if (!isSpitfire)
            {
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustFlameCoreColor, new Vector3(
                    _exhaustProfile.FlameCoreColor.R,
                    _exhaustProfile.FlameCoreColor.G,
                    _exhaustProfile.FlameCoreColor.B));
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustFlameTipColor, new Vector3(
                    _exhaustProfile.FlameTipColor.R,
                    _exhaustProfile.FlameTipColor.G,
                    _exhaustProfile.FlameTipColor.B));
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustFlameIntensity, _exhaustProfile.FlameIntensity);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustShimmerIntensity, _exhaustProfile.ShimmerIntensity);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustJetMode, _exhaustProfile.IsJet ? 1.0f : 0.0f);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustEnginePowers, Vector4.Zero);
            }

            _exhaustPlumes = new MeshInstance3D
            {
                Name = isSpitfire ? "SpitfireExhaustPlumes" : "ShowcaseExhaustPlumes",
                Mesh = BuildShowcaseExhaustPlumeMesh(activeEmitters, _exhaustProfile.IsJet),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                MaterialOverride = _exhaustPlumeMaterial,
                Visible = false,
            };
            ApplyLodRange(_exhaustPlumes, 0.0f, 160.0f);
            AddChild(_exhaustPlumes);
        }

        Shader? smokeShader = ResourceLoader.Load<Shader>("res://assets/shaders/spitfire_exhaust_smoke.gdshader");
        if (smokeShader is not null)
        {
            _exhaustSmokeMaterial = new ShaderMaterial
            {
                Shader = smokeShader,
                RenderPriority = 0,
            };
            _exhaustSmokeMaterial.SetShaderParameter(SmokeAgeParam, 1.0f);
            if (!isSpitfire)
            {
                _exhaustSmokeMaterial.SetShaderParameter(SmokeLateralDriftScale, _exhaustProfile.SmokeLateralDriftScale);
                _exhaustSmokeMaterial.SetShaderParameter(SmokeTintDark, new Vector3(
                    _exhaustProfile.SmokeTintDark.R,
                    _exhaustProfile.SmokeTintDark.G,
                    _exhaustProfile.SmokeTintDark.B));
                _exhaustSmokeMaterial.SetShaderParameter(SmokeTintLight, new Vector3(
                    _exhaustProfile.SmokeTintLight.R,
                    _exhaustProfile.SmokeTintLight.G,
                    _exhaustProfile.SmokeTintLight.B));
                _exhaustSmokeMaterial.SetShaderParameter(SmokeEngineAges, Vector4.One);
            }

            _exhaustSmoke = new MeshInstance3D
            {
                Name = isSpitfire ? "SpitfireStartupSmoke" : "ShowcaseStartupSmoke",
                Mesh = BuildShowcaseStartupSmokeMesh(activeEmitters, isSpitfire),
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                MaterialOverride = _exhaustSmokeMaterial,
                Visible = false,
            };
            ApplyLodRange(_exhaustSmoke, 0.0f, 160.0f);
            AddChild(_exhaustSmoke);
        }
    }

    private static ArrayMesh BuildShowcaseExhaustPlumeMesh(
        ReadOnlySpan<FleetExhaustAndPropModel.ExhaustEmitter> emitters,
        bool isJet)
    {
        // Two crossed longitudinal quads per piston stub (three at 0/60/120 deg for axial
        // turbojet nozzles so the cylindrical plume reads smoothly from all angles), 1 draw call.
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);
        int planeCount = isJet ? 3 : 2;

        for (int i = 0; i < emitters.Length; i++)
        {
            FleetExhaustAndPropModel.ExhaustEmitter e = emitters[i];
            Vector3 origin = new(e.Position.X, e.Position.Y, e.Position.Z);
            Vector3 dir = new Vector3(e.Direction.X, e.Direction.Y, e.Direction.Z).Normalized();
            Vector3 tip = origin + dir * e.PlumeLengthM;
            Vector3 up = new(0.0f, 1.0f, 0.0f);
            Vector3 right = dir.Cross(up).Normalized();
            Vector3 orthoUp = right.Cross(dir).Normalized();

            float sideEncoded = e.SideSign < -0.25f ? 0.0f : (e.SideSign > 0.25f ? 1.0f : 0.5f);
            float engEncoded = e.EngineIndex / 3.0f;
            Color col = new(e.PhaseSeed, sideEncoded, engEncoded, 1.0f);

            for (int p = 0; p < planeCount; p++)
            {
                float ang = isJet
                    ? p * (Mathf.Pi / 3.0f)
                    : (p == 0 ? 0.62f : -0.95f);
                Vector3 wAxis = right * Mathf.Cos(ang) + orthoUp * Mathf.Sin(ang);
                Vector3 nrm = dir.Cross(wAxis).Normalized();

                Vector3 v0 = origin - wAxis * e.StartHalfWidthM;
                Vector3 v1 = origin + wAxis * e.StartHalfWidthM;
                Vector3 v2 = tip + wAxis * e.EndHalfWidthM;
                Vector3 v3 = tip - wAxis * e.EndHalfWidthM;

                void Emit(Vector3 v, Vector2 uv)
                {
                    st.SetNormal(nrm);
                    st.SetColor(col);
                    st.SetUV(uv);
                    st.AddVertex(v);
                }

                Emit(v0, new Vector2(0.0f, 0.0f));
                Emit(v1, new Vector2(0.0f, 1.0f));
                Emit(v2, new Vector2(1.0f, 1.0f));
                Emit(v0, new Vector2(0.0f, 0.0f));
                Emit(v2, new Vector2(1.0f, 1.0f));
                Emit(v3, new Vector2(1.0f, 0.0f));
            }
        }
        return st.Commit();
    }

    private static ArrayMesh BuildShowcaseStartupSmokeMesh(
        ReadOnlySpan<FleetExhaustAndPropModel.ExhaustEmitter> emitters,
        bool isSpitfire)
    {
        // Two crossed volumetric puff quads per emitter (1 draw call).
        // Vertex stores anchor; Normal stores local unit quad corner offset expanded in vertex().
        var st = new SurfaceTool();
        st.Begin(Mesh.PrimitiveType.Triangles);

        Vector3 u0 = new(0.0f, 0.0f, 1.0f);
        Vector3 v0Axis = new(0.0f, 1.0f, 0.0f);
        Vector3 u1 = new(0.707f, 0.0f, 0.707f);
        Vector3 v1Axis = new Vector3(-0.35f, 0.90f, 0.26f).Normalized();

        for (int i = 0; i < emitters.Length; i++)
        {
            FleetExhaustAndPropModel.ExhaustEmitter e = emitters[i];
            Vector3 anchor = isSpitfire
                ? new Vector3(e.Position.X + e.SideSign * 0.015f, e.Position.Y, e.Position.Z + 0.015f)
                : new Vector3(e.Position.X + e.SideSign * 0.015f, e.Position.Y, e.Position.Z + 0.025f);
            float seed = (i * 0.618f) % 1.0f;
            float sideEncoded = e.SideSign < -0.25f ? 0.0f : (e.SideSign > 0.25f ? 1.0f : 0.5f);
            float engEncoded = e.EngineIndex / 3.0f;
            Color col = new(seed, sideEncoded, engEncoded, isSpitfire ? 1.0f : e.SmokeScale);

            for (int b = 0; b < 2; b++)
            {
                Vector3 u = b == 0 ? u0 : u1;
                Vector3 v = b == 0 ? v0Axis : v1Axis;
                Vector3 o0 = (-u - v).Normalized();
                Vector3 o1 = (u - v).Normalized();
                Vector3 o2 = (u + v).Normalized();
                Vector3 o3 = (-u + v).Normalized();

                void Emit(Vector3 offset, Vector2 uv)
                {
                    st.SetNormal(offset);
                    st.SetColor(col);
                    st.SetUV(uv);
                    st.AddVertex(anchor);
                }

                Emit(o0, new Vector2(0.0f, 0.0f));
                Emit(o1, new Vector2(1.0f, 0.0f));
                Emit(o2, new Vector2(1.0f, 1.0f));
                Emit(o0, new Vector2(0.0f, 0.0f));
                Emit(o2, new Vector2(1.0f, 1.0f));
                Emit(o3, new Vector2(0.0f, 1.0f));
            }
        }
        return st.Commit();
    }

    private void UpdateShowcaseExhaust(
        double rpm0, double rpm1, double rpm2, double rpm3,
        double gearPosition, double delta)
    {
        if (!_useShowcaseExhaust || !_exhaustProfile.Enabled)
        {
            return;
        }

        if (!_sceneSunLookedUp)
        {
            _sceneSunLookedUp = true;
            Node? parent = GetParent();
            if (parent is not null)
            {
                int childCount = parent.GetChildCount();
                for (int c = 0; c < childCount; c++)
                {
                    if (parent.GetChild(c) is DirectionalLight3D light)
                    {
                        _sceneSun = light;
                        break;
                    }
                }
            }
        }

        float sunSin = _sceneSun is not null
            ? _sceneSun.GlobalTransform.Basis.Z.Y
            : SkyAtmosphereModel.CurrentSunDirection.Y;
        int engineCount = _propellers.Count > 0 ? _propellers.Count : _exhaustProfile.ExpectedEngineCount;
        FleetExhaustAndPropModel.ExhaustFrameOutput output = FleetExhaustAndPropModel.StepExhaust(
            _aircraftId,
            in _exhaustProfile,
            ref _exhaustState,
            rpm0, rpm1, rpm2, rpm3,
            engineCount,
            gearPosition,
            sunSin,
            delta);

        bool isSpitfire = _aircraftId == "spitfire-mk9";

        if (_exhaustPlumes is not null && _exhaustPlumeMaterial is not null)
        {
            _exhaustPlumes.Visible = output.AnyPlumeVisible;
            if (output.AnyPlumeVisible)
            {
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustPowerNorm, output.PrimaryPowerNorm);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustDuskFactor, output.DuskFactor);
                _exhaustPlumeMaterial.SetShaderParameter(ExhaustTimeParam, output.ExhaustTime);
                if (!isSpitfire)
                {
                    _exhaustPlumeMaterial.SetShaderParameter(ExhaustEnginePowers,
                        new Vector4(output.Power0, output.Power1, output.Power2, output.Power3));
                }
            }
        }

        if (_exhaustSmoke is not null && _exhaustSmokeMaterial is not null)
        {
            if (output.AnySmokeVisible)
            {
                _exhaustSmoke.Visible = true;
                _exhaustSmokeMaterial.SetShaderParameter(SmokeAgeParam, output.PrimarySmokeAge);
                if (!isSpitfire)
                {
                    _exhaustSmokeMaterial.SetShaderParameter(SmokeEngineAges,
                        new Vector4(output.SmokeAge0, output.SmokeAge1, output.SmokeAge2, output.SmokeAge3));
                }
            }
            else if (_exhaustSmoke.Visible)
            {
                _exhaustSmoke.Visible = false;
            }
        }
    }

}
