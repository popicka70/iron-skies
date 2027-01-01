using Godot;

namespace IronSkies.Game;

/// <summary>
/// Full-screen cockpit visual physiology overlay rendering WWII pilot grey-out, organic
/// radial blackout tunnel vision, and negative-G capillary redout.
/// <para>
/// Layered below <see cref="InGameMenu"/> (layer 100) and <see cref="MapEditorController"/>
/// (layer 50) so pause/confirmation dialogs remain crisp and readable. Strictly sets
/// <c>Visible = false</c> whenever <see cref="PilotGVisionModel.PilotGVisionSample.Active"/>
/// is <c>false</c>, incurring zero draw calls and zero GPU cost in normal flight, takeoffs,
/// and external camera modes.
/// </para>
/// </summary>
public sealed partial class PilotGVisionOverlay : CanvasLayer
{
    private const string ShaderPath = "res://assets/shaders/pilot_g_vision.gdshader";

    /// <summary>
    /// Canvas layer index above the default HUD (1) and strictly below MapEditor (50) and
    /// <see cref="InGameMenu"/> (100).
    /// </summary>
    public const int OverlayLayer = 20;

    private static readonly StringName ParamGreyOut = new("grey_out");
    private static readonly StringName ParamBlackout = new("blackout");
    private static readonly StringName ParamTunnelStrength = new("tunnel_strength");
    private static readonly StringName ParamRedOut = new("red_out");
    private static readonly StringName ParamPulsePhase = new("pulse_phase");

    private PilotGVisionModel _model;
    private ColorRect? _rect;
    private ShaderMaterial? _material;
    private PilotGVisionModel.PilotGVisionSample _lastSample;

    /// <summary>Most recently evaluated physiological sample.</summary>
    public PilotGVisionModel.PilotGVisionSample CurrentSample => _lastSample;

    /// <summary>Builds the full-screen shader rect; starts hidden (<c>Visible = false</c>).</summary>
    public void Build()
    {
        Name = "PilotGVisionOverlay";
        Layer = OverlayLayer;
        Visible = false;

        Shader? shader = ResourceLoader.Load<Shader>(ShaderPath);
        if (shader is null)
        {
            GD.PushWarning($"[pilot-g-vision] shader not found at {ShaderPath}; overlay disabled.");
            return;
        }

        _material = new ShaderMaterial { Shader = shader };
        _rect = new ColorRect
        {
            Name = "PilotGVisionRect",
            Color = Colors.White,
            MouseFilter = Control.MouseFilterEnum.Ignore,
            Material = _material,
        };
        _rect.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        AddChild(_rect);
    }

    /// <summary>
    /// Advances pilot G-vision physiology from the aircraft normal load factor and applies
    /// shader uniforms with zero per-frame managed allocations.
    /// </summary>
    public void Step(double normalG, double deltaSeconds, bool inCockpit, bool pilotWounded = false) =>
        Step(normalG, deltaSeconds, inCockpit, pilotWounded, pilotHealth01: 1.0, pilotPainShock: 0.0, pilotBleeding: false);

    /// <summary>
    /// Advances pilot G-vision and wound physiology from aircraft load factor and live
    /// <see cref="IronSkies.FlightModel.Aircraft.AirframeDamageState"/> pilot health with zero
    /// per-frame managed allocations.
    /// </summary>
    public void Step(
        double normalG,
        double deltaSeconds,
        bool inCockpit,
        bool pilotWounded,
        double pilotHealth01,
        double pilotPainShock = 0.0,
        bool pilotBleeding = false)
    {
        PilotGVisionModel.PilotGVisionSample sample = _model.Step(
            normalG, deltaSeconds, inCockpit, pilotWounded, pilotHealth01, pilotPainShock, pilotBleeding);
        _lastSample = sample;

        if (!sample.Active || _material is null)
        {
            if (Visible)
            {
                Visible = false;
            }
            return;
        }

        _material.SetShaderParameter(ParamGreyOut, sample.GreyOut);
        _material.SetShaderParameter(ParamBlackout, sample.Blackout);
        _material.SetShaderParameter(ParamTunnelStrength, sample.TunnelStrength);
        _material.SetShaderParameter(ParamRedOut, sample.RedOut);
        _material.SetShaderParameter(ParamPulsePhase, sample.PulsePhase);

        if (!Visible)
        {
            Visible = true;
        }
    }

    /// <summary>Immediately clears pilot physiological state and hides the overlay.</summary>
    public void Reset()
    {
        _model.Reset();
        _lastSample = default;
        if (Visible)
        {
            Visible = false;
        }
    }
}
