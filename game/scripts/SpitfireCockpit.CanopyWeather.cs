using System;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.Game;

internal sealed partial class SpitfireCockpit
{
    /// <summary>
    /// Zero-allocation binder driving canopy raindrop, slipstream streak, frost, windscreen oil
    /// splatter (<c>weather_oil</c>), and cockpit-only cabin smoke haze (<c>cockpit_smoke.gdshader</c>)
    /// across exterior-facing glazing panes (<c>HoodPane</c>, <c>ArmourPane</c>, <c>QuarterPanes</c>).
    /// Strictly skips updates when dry/clean so clear/midday, chase view, and Gallery incur zero
    /// shader churn and zero GPU draw calls (Spec 0086, Spec 0160).
    /// </summary>
    internal sealed class CanopyWeatherRig
    {
        private static readonly StringName ParamWeatherRain = new("weather_rain");
        private static readonly StringName ParamWeatherStretch = new("weather_stretch");
        private static readonly StringName ParamWeatherFrost = new("weather_frost");
        private static readonly StringName ParamWeatherCloudMist = new("weather_cloud_mist");
        private static readonly StringName ParamWeatherOil = new("weather_oil");
        private static readonly StringName ParamWeatherFlash = new("weather_flash");
        private static readonly StringName ParamWeatherTime = new("weather_time");
        private static readonly StringName ParamWeatherFlow = new("weather_flow");
        private static readonly StringName ParamWeatherEyeRef = new("weather_eye_ref");
        private static readonly StringName ParamWeatherLightColor = new("weather_light_color");

        private static readonly StringName ParamSmokeIntensity = new("smoke_intensity");
        private static readonly StringName ParamHeatSting = new("heat_sting");
        private static readonly StringName ParamSmokeTime = new("time_sec");

        private readonly ShaderMaterial[] _materials;
        private readonly bool _updatePassiveLightColor;
        private readonly Node3D? _cockpitRoot;
        private bool _wasDry = true;
        private float _flowPhase;
        private float _water = -1.0f;
        private int _lastAtmoRevision = -1;

        private CanvasLayer? _smokeLayer;
        private ShaderMaterial? _smokeMat;
        private bool _smokeShaderMissing;
        private bool _smokeVisible;
        private bool _visibilityHooked;
        private float _smokeTimeSec;

        public CanopyWeatherRig(
            ShaderMaterial[] materials,
            Vector3 eyeRef,
            bool updatePassiveLightColor,
            Node3D? cockpitRoot = null)
        {
            _materials = materials;
            _updatePassiveLightColor = updatePassiveLightColor;
            _cockpitRoot = cockpitRoot;
            for (int i = 0; i < _materials.Length; i++)
            {
                _materials[i].SetShaderParameter(ParamWeatherEyeRef, eyeRef);
            }
        }

        public void SetCockpitActive(bool active)
        {
            if (!active && _smokeVisible && _smokeLayer is not null && GodotObject.IsInstanceValid(_smokeLayer))
            {
                _smokeLayer.Visible = false;
                _smokeVisible = false;
            }
        }

        public void Update(AircraftSimulator sim)
        {
            double dt = Engine.GetMainLoop() is SceneTree { Paused: false } tree ? tree.Root.GetProcessDeltaTime() : 0.0;
            UpdateCockpitSmoke(sim.AirframeDamage, dt);

            if (_materials.Length == 0)
            {
                return;
            }

            World.PrecipitationController.PrecipitationSnapshot precip = World.PrecipitationController.Current;
            double iasMs = Math.Sqrt(Math.Max(0.0, 2.0 * sim.Telemetry.DynamicPressurePa / Isa.SeaLevelDensityKgM3));
            CanopyWeatherFxModel.CanopyWeatherSample sample = CanopyWeatherFxModel.Compute(
                precip.RainIntensity,
                precip.SnowIntensity,
                precip.LightningFlash,
                iasMs,
                sim.State.AltitudeMeters,
                precip.ElapsedTimeSec,
                precip.CloudMistIntensity);

            float oilFraction = (float)Math.Clamp(sim.WindscreenOilFraction, 0.0, AirframeDamageState.MaxWindscreenOil);

            // Water outlasts the rain: the air flow drives it back, or it dries at a stand.
            _water = _water < 0.0f
                ? sample.RainStrength
                : CanopyWeatherFxModel.AdvanceWater(_water, dt, sample.RainStrength, iasMs);
            if (!sample.AnyActive && _water <= 0.0f && oilFraction <= 0.001f)
            {
                if (_wasDry)
                {
                    return;
                }

                _wasDry = true;
                ApplyUniforms(0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, Vector2.Zero);
                return;
            }

            float flowDrive = MathF.Max(_water, oilFraction * 0.45f);
            _flowPhase = CanopyWeatherFxModel.AdvanceFlowPhase(_flowPhase, dt, iasMs, flowDrive);

            if (_updatePassiveLightColor)
            {
                int rev = World.SkyAtmosphereModel.CurrentRevision;
                if (_lastAtmoRevision != rev)
                {
                    _lastAtmoRevision = rev;
                    World.SkyAtmosphereState atm = World.SkyAtmosphereModel.Current;
                    float nightDim = Mathf.Lerp(1.0f, 0.24f, atm.NightFactor);
                    Color wxLight = new(
                        Mathf.Clamp((atm.SkyHorizonColor.R * 0.72f + atm.SunDiscColor.R * 0.28f) * nightDim, 0.08f, 1.15f),
                        Mathf.Clamp((atm.SkyHorizonColor.G * 0.72f + atm.SunDiscColor.G * 0.28f) * nightDim, 0.09f, 1.15f),
                        Mathf.Clamp((atm.SkyHorizonColor.B * 0.72f + atm.SunDiscColor.B * 0.28f) * nightDim, 0.12f, 1.20f));
                    for (int i = 0; i < _materials.Length; i++)
                    {
                        _materials[i].SetShaderParameter(ParamWeatherLightColor, wxLight);
                    }
                }
            }

            _wasDry = false;
            ApplyUniforms(
                _water,
                CanopyWeatherFxModel.ComputeSlipstreamStretch(iasMs),
                sample.FrostRimeStrength,
                sample.CloudMistStrength,
                oilFraction,
                sample.LightningGlint,
                _flowPhase,
                new Vector2(
                    (float)Math.Clamp(sim.Telemetry.BetaRad, -0.5, 0.5),
                    (float)Math.Clamp(sim.Telemetry.AlphaRad, -0.3, 0.5)));
        }

        private void UpdateCockpitSmoke(AirframeDamageState af, double dt)
        {
            if (_cockpitRoot is null || !GodotObject.IsInstanceValid(_cockpitRoot))
            {
                return;
            }

            bool inCockpit = _cockpitRoot.Visible && _cockpitRoot.IsVisibleInTree();
            float smoke = AirframeDamageVisualModel.ComputeCockpitSmokeIntensity(
                af.EquipmentFailures, af.CockpitTemperatureC, inCockpit);
            float sting = AirframeDamageVisualModel.ComputeCockpitHeatSting(
                af.CockpitTemperatureC, inCockpit);

            if (smoke <= 0.001f && sting <= 0.001f)
            {
                if (_smokeVisible && _smokeLayer is not null && GodotObject.IsInstanceValid(_smokeLayer))
                {
                    _smokeLayer.Visible = false;
                    _smokeVisible = false;
                }
                return;
            }

            if (_smokeLayer is null)
            {
                if (_smokeShaderMissing)
                {
                    return;
                }
                if (GD.Load<Shader>("res://assets/shaders/cockpit_smoke.gdshader") is not Shader shader)
                {
                    _smokeShaderMissing = true;
                    return;
                }

                _smokeMat = new ShaderMaterial { Shader = shader };
                var rect = new ColorRect
                {
                    Name = "CockpitSmokeRect",
                    MouseFilter = Control.MouseFilterEnum.Ignore,
                    Color = Colors.White,
                    Material = _smokeMat,
                };
                rect.SetAnchorsPreset(Control.LayoutPreset.FullRect);
                rect.OffsetLeft = 0.0f;
                rect.OffsetTop = 0.0f;
                rect.OffsetRight = 0.0f;
                rect.OffsetBottom = 0.0f;

                _smokeLayer = new CanvasLayer
                {
                    Name = "CockpitSmokeLayer",
                    Layer = 0, // Above 3D cockpit scene, strictly below 2D HUD (Layer 1) and PilotGVisionOverlay (Layer 20)
                    Visible = false,
                };
                _smokeLayer.AddChild(rect);
                _cockpitRoot.AddChild(_smokeLayer);
                if (!_visibilityHooked)
                {
                    _visibilityHooked = true;
                    _cockpitRoot.VisibilityChanged += OnCockpitRootVisibilityChanged;
                }
            }

            if (_smokeMat is null || _smokeLayer is null || !GodotObject.IsInstanceValid(_smokeLayer))
            {
                return;
            }

            _smokeTimeSec += (float)Math.Clamp(dt, 0.0, 0.1);
            if (_smokeTimeSec > 3600.0f) _smokeTimeSec -= 3600.0f;
            _smokeMat.SetShaderParameter(ParamSmokeIntensity, smoke);
            _smokeMat.SetShaderParameter(ParamHeatSting, sting);
            _smokeMat.SetShaderParameter(ParamSmokeTime, _smokeTimeSec);
            if (!_smokeVisible)
            {
                _smokeLayer.Visible = true;
                _smokeVisible = true;
            }
        }

        private void OnCockpitRootVisibilityChanged()
        {
            if (_smokeLayer is null || !GodotObject.IsInstanceValid(_smokeLayer))
            {
                return;
            }
            if (_cockpitRoot is null || !GodotObject.IsInstanceValid(_cockpitRoot) || !_cockpitRoot.Visible)
            {
                _smokeLayer.Visible = false;
                _smokeVisible = false;
            }
        }

        private void ApplyUniforms(
            float rain, float stretch, float frost, float cloudMist, float oil, float flash, float time, Vector2 flow)
        {
            for (int i = 0; i < _materials.Length; i++)
            {
                ShaderMaterial mat = _materials[i];
                mat.SetShaderParameter(ParamWeatherRain, rain);
                mat.SetShaderParameter(ParamWeatherStretch, stretch);
                mat.SetShaderParameter(ParamWeatherFrost, frost);
                mat.SetShaderParameter(ParamWeatherCloudMist, cloudMist);
                mat.SetShaderParameter(ParamWeatherOil, oil);
                mat.SetShaderParameter(ParamWeatherFlash, flash);
                mat.SetShaderParameter(ParamWeatherTime, time);
                mat.SetShaderParameter(ParamWeatherFlow, flow);
            }
        }
    }
}
