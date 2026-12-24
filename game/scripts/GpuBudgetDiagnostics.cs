using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;

namespace IronSkies.Game;

/// <summary>
/// Spec 0038 (L3) GPU-budget diagnostics. Every flag is off by default and exists so the cost of
/// one feature at a time can be measured with <c>tools/gpu_attribution.sh</c>; none of them is a
/// setting. Parsed once in <c>Main</c> next to the other <c>--no-*</c> diagnostics and applied
/// after <see cref="GraphicsQualityApplier.Apply"/> (and again whenever it re-runs).
/// <list type="bullet">
/// <item><c>--no-ssil</c>, <c>--no-glow</c>, <c>--no-shadows</c>, <c>--no-shadow-blend</c>, <c>--no-precipitation</c></item>
/// <item><c>--ssao-half</c>, <c>--ssao-full</c> (the pre-0038-L3 Ultra), <c>--ssao-quality 0..4</c>; <c>--cloud-checker 1</c> restores the
/// pre-0038-L3 Ultra cloud march</item>
/// <item><c>--shadow-atlas N</c>, <c>--shadow-distance M</c>, <c>--shadow-filter hard|very-low|low|medium|high|ultra</c></item>
/// <item><c>--volfog-size N</c> (volume width and depth), <c>--no-volfog-temporal</c></item>
/// <item><c>--cloud-steps N</c>, <c>--cloud-light-steps N</c>, <c>--cloud-checker N</c>, <c>--cloud-scale F</c>, <c>--cloud-max-extent N</c></item>
/// <item><c>--no-draw-order</c> (Godot's own order of opaque objects)</item>
/// <item><c>--no-near-detail</c> (buildings without the near kit and roof furniture, spec 0078)</item>
/// <item><c>--agx WxCxE</c>: AgX white level, contrast and exposure, to compare tone curves (spec 0075)</item>
/// <item><c>--hide-nodes a,b</c> / <c>--hide-material a,b</c> (substring match on node / material resource name, re-applied every second)</item>
/// <item><c>--gpu-sweep "name=flag:value:flag,name2=..."</c>: after the spawn hand-off, apply each step's
/// flags in turn inside one process with the flight paused (<c>--gpu-sweep-after</c> 14 s after the hand-off,
/// <c>--gpu-sweep-settle</c> 3 s, <c>--gpu-sweep-measure</c> 4 s), print <c>[gpu-sweep] name gpu_p50=...</c>
/// per step and quit; <c>--gpu-sweep-shots &lt;dir&gt;</c> also saves the view of every step as
/// <c>&lt;dir&gt;/&lt;step&gt;/f0001.png</c> (lossless, as <c>--frame-dump</c>) for PSNR comparison;
/// <c>tools/gpu_attribution.sh sweep</c>.</item>
/// <item><c>--uhd-ultra-budget [--uhd-ultra-budget-mode ao-off|keep-ao]</c>: the proposed 4K rule for Ultra
/// (see <see cref="GraphicsQualityModel.UhdUltraBudgetProfile"/>), an owner decision.</item>
/// </list>
/// </summary>
internal static class GpuBudgetDiagnostics
{
    internal static bool NoSsil { get; private set; }
    internal static bool NoGlow { get; private set; }
    internal static bool NoShadows { get; private set; }
    internal static bool NoShadowBlend { get; private set; }
    internal static bool NoPrecipitation { get; private set; }
    internal static bool NoVolFogTemporal { get; private set; }
    internal static bool SsaoHalf { get; private set; }
    internal static bool SsaoFull { get; private set; }
    internal static int SsaoQuality { get; private set; } = -1;
    internal static int ShadowAtlas { get; private set; }
    internal static double ShadowDistance { get; private set; }
    internal static RenderingServer.ShadowQuality? ShadowFilter { get; private set; }
    internal static int VolFogSize { get; private set; }
    internal static int CloudSteps { get; private set; }
    internal static int CloudLightSteps { get; private set; }
    internal static int CloudChecker { get; private set; }
    internal static double CloudScale { get; private set; }
    internal static int CloudMaxExtent { get; private set; }

    /// <summary><c>--no-draw-order</c>: opaque world materials without <see cref="World.WorldDrawOrder"/>.</summary>
    internal static bool NoDrawOrder { get; private set; }

    /// <summary><c>--no-near-detail</c>: buildings without the near kit and roof furniture of spec 0078.</summary>
    internal static bool NoNearDetail { get; private set; }

    /// <summary><c>--agx</c>: white level, contrast, exposure; zero when not given.</summary>
    internal static Vector3 Agx { get; private set; }

    /// <summary><c>--shadow-splits a:b:c[:bias:normalBias]</c>: ends of the first three cascades in metres.</summary>
    internal static float[] ShadowSplits { get; private set; } = Array.Empty<float>();

    /// <summary><c>--shadow-bits 16|32</c>.</summary>
    internal static int ShadowBits { get; private set; }

    internal static string[] HideNodes { get; private set; } = Array.Empty<string>();
    internal static string[] HideMaterials { get; private set; } = Array.Empty<string>();

    private static bool _handoffDone;
    private static double _handoffSec;

    /// <summary>The spawn hand-off finished (called by <c>Main</c>); starts the optional sweep clock.</summary>
    internal static void MarkHandoff()
    {
        _handoffDone = true;
        _handoffSec = Time.GetTicksMsec() / 1000.0;
    }

    internal static bool HandoffDone => _handoffDone;
    internal static double HandoffSeconds => _handoffSec;

    /// <summary>The proposed 4K budget rule for <c>Ultra</c> (default off; owner decision).</summary>
    internal static bool UhdUltraBudget { get; private set; }

    /// <summary><c>--uhd-ultra-budget-mode ao-off|keep-ao</c> (default <c>ao-off</c>).</summary>
    internal static UhdUltraBudgetMode UhdUltraBudgetMode { get; private set; }

    internal static bool AnyCloudOverride =>
        CloudSteps > 0 || CloudLightSteps > 0 || CloudChecker > 0 || CloudScale > 0.0 || CloudMaxExtent > 0;

    internal static void Parse(Func<string, bool> hasFlag, Func<string, string?> readOption)
    {
        NoSsil = hasFlag("--no-ssil");
        NoGlow = hasFlag("--no-glow");
        NoShadows = hasFlag("--no-shadows");
        NoShadowBlend = hasFlag("--no-shadow-blend");
        NoPrecipitation = hasFlag("--no-precipitation");
        NoVolFogTemporal = hasFlag("--no-volfog-temporal");
        SsaoHalf = hasFlag("--ssao-half");
        SsaoFull = hasFlag("--ssao-full");
        SsaoQuality = ParseInt(readOption("--ssao-quality"), -1);
        ShadowAtlas = ParseInt(readOption("--shadow-atlas"), 0);
        ShadowDistance = ParseDouble(readOption("--shadow-distance"));
        ShadowBits = ParseInt(readOption("--shadow-bits"), 0);
        ShadowSplits = Array.ConvertAll(
            (readOption("--shadow-splits") ?? "").Split(':', StringSplitOptions.RemoveEmptyEntries),
            s => (float)ParseDouble(s));
        ShadowFilter = ParseShadowFilter(readOption("--shadow-filter"));
        VolFogSize = ParseInt(readOption("--volfog-size"), 0);
        CloudSteps = ParseInt(readOption("--cloud-steps"), 0);
        CloudLightSteps = ParseInt(readOption("--cloud-light-steps"), 0);
        CloudChecker = ParseInt(readOption("--cloud-checker"), 0);
        CloudScale = ParseDouble(readOption("--cloud-scale"));
        CloudMaxExtent = ParseInt(readOption("--cloud-max-extent"), 0);
        NoDrawOrder = hasFlag("--no-draw-order");
        NoNearDetail = hasFlag("--no-near-detail");
        string[] agx = (readOption("--agx") ?? "").Split('x');
        Agx = agx.Length == 3
            ? new Vector3((float)ParseDouble(agx[0]), (float)ParseDouble(agx[1]), (float)ParseDouble(agx[2]))
            : Vector3.Zero;
        HideNodes = SplitList(readOption("--hide-nodes"));
        HideMaterials = SplitList(readOption("--hide-material"));
        UhdUltraBudget = hasFlag("--uhd-ultra-budget");
        UhdUltraBudgetMode = readOption("--uhd-ultra-budget-mode")?.Trim().ToLowerInvariant() == "keep-ao"
            ? UhdUltraBudgetMode.KeepAo
            : UhdUltraBudgetMode.AoOff;
    }

    /// <summary>Applies the environment / light / rendering-server overrides (idempotent).</summary>
    internal static void Apply(Godot.Environment? environment, DirectionalLight3D? sun, DirectionalLight3D? moon)
    {
        if (environment is not null)
        {
            if (NoSsil)
            {
                environment.SsilEnabled = false;
            }

            if (NoGlow)
            {
                environment.GlowEnabled = false;
            }

            if (Agx.X > 0.0f)
            {
                environment.TonemapAgxWhite = Agx.X;
                environment.TonemapAgxContrast = Agx.Y;
                environment.TonemapExposure = Agx.Z;
            }

            if (NoVolFogTemporal)
            {
                environment.VolumetricFogTemporalReprojectionEnabled = false;
            }
        }

        _sunRef = sun;
        _moonRef = moon;
        ApplyLight(sun, isSun: true);
        ApplyLight(moon, isSun: false);
        _shadowsForcedOff = NoShadows;

        if (DisplayServer.GetName() == "headless")
        {
            return;
        }

        if (ShadowAtlas > 0 || ShadowBits > 0)
        {
            RenderingServer.DirectionalShadowAtlasSetSize(
                ShadowAtlas > 0 ? ShadowAtlas : 4096, is16Bits: ShadowBits != 32);
        }

        if (ShadowFilter is { } filter)
        {
            RenderingServer.DirectionalSoftShadowFilterSetQuality(filter);
        }

        if (SsaoHalf || SsaoFull || SsaoQuality >= 0)
        {
            GraphicsQualityProfile profile = GraphicsQualityModel.ProfileFor(GameSettings.GraphicsQuality);
            int quality = SsaoQuality >= 0 ? SsaoQuality : profile.SsaoQuality;
            bool half = !SsaoFull && (SsaoHalf || profile.SsaoHalfSize);
            RenderingServer.EnvironmentSetSsaoQuality(
                quality switch
                {
                    0 => RenderingServer.EnvironmentSsaoQuality.VeryLow,
                    1 => RenderingServer.EnvironmentSsaoQuality.Low,
                    2 => RenderingServer.EnvironmentSsaoQuality.Medium,
                    3 => RenderingServer.EnvironmentSsaoQuality.High,
                    _ => RenderingServer.EnvironmentSsaoQuality.Ultra,
                },
                halfSize: half,
                adaptiveTarget: 0.5f,
                blurPasses: 2,
                fadeOutFrom: 50.0f,
                fadeOutTo: 300.0f);
        }

        if (VolFogSize > 0)
        {
            RenderingServer.EnvironmentSetVolumetricFogVolumeSize(VolFogSize, VolFogSize);
        }
    }

    private static bool _shadowsForcedOff;
    private static DirectionalLight3D? _sunRef;
    private static DirectionalLight3D? _moonRef;

    /// <summary>
    /// Every frame: <c>--no-shadows</c> must survive the weather controller, which re-enables the
    /// sun's shadows whenever it refreshes the atmosphere (every 0.2 s in non-calm weather).
    /// </summary>
    internal static void Enforce()
    {
        if (NoShadows)
        {
            if (_sunRef is { ShadowEnabled: true })
            {
                _sunRef.ShadowEnabled = false;
            }

            if (_moonRef is { ShadowEnabled: true })
            {
                _moonRef.ShadowEnabled = false;
            }
        }
    }

    private static void ApplyLight(DirectionalLight3D? light, bool isSun)
    {
        if (light is null)
        {
            return;
        }

        if (NoShadows)
        {
            light.ShadowEnabled = false;
        }
        else if (_shadowsForcedOff && isSun)
        {
            // Leaving --no-shadows inside a sweep: only the sun casts shadows by day.
            light.ShadowEnabled = true;
        }

        if (NoShadowBlend)
        {
            light.DirectionalShadowBlendSplits = false;
        }

        if (ShadowDistance > 0.0)
        {
            light.DirectionalShadowMaxDistance = (float)ShadowDistance;
        }

        if (ShadowSplits.Length >= 3)
        {
            float far = light.DirectionalShadowMaxDistance;
            light.DirectionalShadowSplit1 = ShadowSplits[0] / far;
            light.DirectionalShadowSplit2 = ShadowSplits[1] / far;
            light.DirectionalShadowSplit3 = ShadowSplits[2] / far;
            if (ShadowSplits.Length >= 5)
            {
                light.ShadowBias = ShadowSplits[3];
                light.ShadowNormalBias = ShadowSplits[4];
            }
        }
    }

    /// <summary>Applies the cloud overrides to a quality config (identity when no flag is set).</summary>
    internal static VolumetricCloudQualityConfig Override(in VolumetricCloudQualityConfig cfg) => cfg with
    {
        ResolutionScale = CloudScale > 0.0 ? CloudScale : cfg.ResolutionScale,
        CheckerboardSize = CloudChecker > 0 ? CloudChecker : cfg.CheckerboardSize,
        PrimarySteps = CloudSteps > 0 ? CloudSteps : cfg.PrimarySteps,
        LightSteps = CloudLightSteps > 0 ? CloudLightSteps : cfg.LightSteps,
    };

    /// <summary>Creates the optional probe nodes under <paramref name="host"/>.</summary>
    internal static void AddProbes(Node host, Action<string[]> applySweepStep, Func<string, string?> readOption)
    {
        if (readOption("--gpu-sweep") is { Length: > 0 } sweep && DisplayServer.GetName() != "headless")
        {
            host.AddChild(new GpuSweepRunner(
                sweep,
                applySweepStep,
                ParseDouble(readOption("--gpu-sweep-after"), 14.0),
                ParseDouble(readOption("--gpu-sweep-settle"), 3.0),
                ParseDouble(readOption("--gpu-sweep-measure"), 4.0),
                readOption("--gpu-sweep-shots")));
        }

        if (NoShadows || readOption("--gpu-sweep") is not null)
        {
            host.AddChild(new GpuBudgetEnforcer());
        }

        if (HideNodes.Length > 0 || HideMaterials.Length > 0)
        {
            host.AddChild(new GpuBudgetNodeHider(HideNodes, HideMaterials));
        }
    }

    private static int ParseInt(string? text, int fallback) =>
        int.TryParse(text, NumberStyles.Integer, CultureInfo.InvariantCulture, out int v) ? v : fallback;

    private static double ParseDouble(string? text, double fallback = 0.0) =>
        double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double v)
        && double.IsFinite(v) ? v : fallback;

    private static string[] SplitList(string? text) =>
        string.IsNullOrWhiteSpace(text)
            ? Array.Empty<string>()
            : text.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);

    private static RenderingServer.ShadowQuality? ParseShadowFilter(string? text) =>
        text?.Trim().ToLowerInvariant() switch
        {
            "hard" => RenderingServer.ShadowQuality.Hard,
            "very-low" => RenderingServer.ShadowQuality.SoftVeryLow,
            "low" => RenderingServer.ShadowQuality.SoftLow,
            "medium" => RenderingServer.ShadowQuality.SoftMedium,
            "high" => RenderingServer.ShadowQuality.SoftHigh,
            "ultra" => RenderingServer.ShadowQuality.SoftUltra,
            _ => null,
        };
}

/// <summary>
/// <c>--hide-nodes</c> / <c>--hide-material</c>: once a second hides every 3D node whose name
/// contains one of the given substrings (<c>=Name</c>: equals) and every mesh surface whose material
/// resource name does, and logs the first matches, so a cockpit or scene part can be taken out of a
/// measurement without touching the code that owns it (a pattern with a <c>/</c> must end the node path).
/// </summary>
internal sealed partial class GpuBudgetNodeHider : Node
{
    private readonly string[] _nodePatterns;
    private readonly string[] _materialPatterns;
    private readonly HashSet<ulong> _hidden = new();
    private double _sinceScan = 1.0;
    private int _logged;

    public GpuBudgetNodeHider(string[] nodePatterns, string[] materialPatterns)
    {
        _nodePatterns = nodePatterns;
        _materialPatterns = materialPatterns;
        Name = "GpuBudgetNodeHider";
    }

    public override void _Process(double delta)
    {
        _sinceScan += delta;
        if (_sinceScan < 1.0)
        {
            return;
        }

        _sinceScan = 0.0;
        Scan(GetTree().Root);
    }

    private void Scan(Node node)
    {
        if (node is Node3D node3D && NameMatches(node3D))
        {
            HideInstance(node3D);
        }
        else if (_materialPatterns.Length > 0 && node is GeometryInstance3D geometry)
        {
            HideMatchingSurfaces(geometry);
        }

        foreach (Node child in node.GetChildren())
        {
            Scan(child);
        }
    }

    private void HideInstance(Node3D node)
    {
        if (node.Visible)
        {
            node.Visible = false;
        }

        if (_hidden.Add(node.GetInstanceId()) && _logged++ < 40)
        {
            GD.Print($"[hide] {node.GetPath()}");
        }
    }

    // A pattern starting with '=' must equal the node name; one containing '/' must be a suffix of the
    // node path; any other pattern is a substring of the name.
    private bool NameMatches(Node3D node)
    {
        string name = node.Name.ToString();
        foreach (string p in _nodePatterns)
        {
            bool match;
            if (p.Contains('/'))
            {
                match = name.Equals(p[(p.LastIndexOf('/') + 1)..], StringComparison.OrdinalIgnoreCase)
                    && node.GetPath().ToString().EndsWith(p, StringComparison.OrdinalIgnoreCase);
            }
            else if (p.StartsWith('='))
            {
                match = name.Equals(p[1..], StringComparison.OrdinalIgnoreCase);
            }
            else
            {
                match = name.Contains(p, StringComparison.OrdinalIgnoreCase);
            }

            if (match)
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Hides an instance whose surfaces all use a matching material, otherwise only the matching
    /// surfaces (a vertex shader that clips every vertex), so a merged mesh with one glass surface keeps
    /// the rest of its geometry in the measurement.
    /// </summary>
    private void HideMatchingSurfaces(GeometryInstance3D geometry)
    {
        if (geometry.MaterialOverride is { } over && MaterialMatches(over))
        {
            HideInstance(geometry);
            return;
        }

        if (geometry is not MeshInstance3D { Mesh: { } mesh } mi)
        {
            return;
        }

        int surfaces = mesh.GetSurfaceCount();
        int matching = 0;
        for (int s = 0; s < surfaces; s++)
        {
            if (mi.GetActiveMaterial(s) is { } m && MaterialMatches(m))
            {
                matching++;
            }
        }

        if (matching == 0)
        {
            return;
        }

        if (matching == surfaces)
        {
            HideInstance(mi);
            return;
        }

        for (int s = 0; s < surfaces; s++)
        {
            if (mi.GetActiveMaterial(s) is { } m && MaterialMatches(m))
            {
                mi.SetSurfaceOverrideMaterial(s, ClipMaterial());
                if (_logged++ < 40)
                {
                    GD.Print($"[hide] {mi.GetPath()} surface {s} ({m.ResourceName})");
                }
            }
        }
    }

    private static ShaderMaterial? s_clip;

    private static ShaderMaterial ClipMaterial() => s_clip ??= new ShaderMaterial
    {
        Shader = new Shader
        {
            Code = "shader_type spatial; render_mode unshaded; "
                + "void vertex() { POSITION = vec4(2.0, 2.0, 2.0, 1.0); } void fragment() { ALBEDO = vec3(0.0); }",
        },
    };

    private bool MaterialMatches(Material material)
    {
        string resName = material.ResourceName ?? string.Empty;
        foreach (string p in _materialPatterns)
        {
            if (resName.Contains(p, StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }

        return false;
    }
}

/// <summary>
/// <c>--gpu-sweep</c>: measures several feature switches in one process. Each step is
/// <c>name=flags</c> (flags joined with <c>:</c>, the same vocabulary as the command line); the runner
/// applies it, waits <c>settle</c> seconds, then records the main viewport's GPU time
/// (<c>viewport_get_measured_render_time_gpu</c>, as the pacing trace) for <c>measure</c> seconds and
/// prints its p50 (nearest rank). The game quits after the last step.
/// </summary>
internal sealed partial class GpuSweepRunner : Node
{
    private enum Phase { WaitHandoff, Settle, Measure, Done }

    private readonly (string Name, string[] Args)[] _steps;
    private readonly Action<string[]> _apply;
    private readonly double _after;
    private readonly double _settle;
    private readonly double _measure;
    private readonly string? _shotsDir;
    private readonly List<double> _gpu = new(512);
    private readonly List<double> _frame = new(512);
    private Rid _viewport;
    private Phase _phase = Phase.WaitHandoff;
    private int _index;
    private double _phaseStart;

    public GpuSweepRunner(
        string spec, Action<string[]> apply, double after, double settle, double measure, string? shotsDir)
    {
        _shotsDir = shotsDir;
        var steps = new List<(string, string[])>();
        foreach (string raw in spec.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            int eq = raw.IndexOf('=');
            string name = eq < 0 ? raw : raw[..eq];
            string[] args = eq < 0 || eq == raw.Length - 1
                ? Array.Empty<string>()
                : raw[(eq + 1)..].Split(':', StringSplitOptions.RemoveEmptyEntries);
            steps.Add((name, args));
        }

        _steps = steps.ToArray();
        _apply = apply;
        _after = after;
        _settle = settle;
        _measure = measure;
        Name = "GpuSweepRunner";
        ProcessPriority = int.MaxValue;
        ProcessMode = ProcessModeEnum.Always;
    }

    public override void _Ready()
    {
        _viewport = GetViewport().GetViewportRid();
        RenderingServer.ViewportSetMeasureRenderTime(_viewport, true);
    }

    public override void _Process(double delta)
    {
        double now = Time.GetTicksMsec() / 1000.0;
        switch (_phase)
        {
            case Phase.WaitHandoff:
                if (GpuBudgetDiagnostics.HandoffDone && now - GpuBudgetDiagnostics.HandoffSeconds >= _after)
                {
                    BeginStep(now);
                }

                break;
            case Phase.Settle:
                if (now - _phaseStart >= _settle)
                {
                    _phase = Phase.Measure;
                    _phaseStart = now;
                    _gpu.Clear();
                    _frame.Clear();
                }

                break;
            case Phase.Measure:
                _gpu.Add(RenderingServer.ViewportGetMeasuredRenderTimeGpu(_viewport));
                _frame.Add(delta * 1000.0);
                if (now - _phaseStart >= _measure)
                {
                    Report();
                    _index++;
                    if (_index >= _steps.Length)
                    {
                        _phase = Phase.Done;
                        GD.Print("[gpu-sweep] done");
                        GetTree().Quit();
                    }
                    else
                    {
                        BeginStep(now);
                    }
                }

                break;
        }
    }

    private void BeginStep(double now)
    {
        if (!GetTree().Paused)
        {
            // Freeze the flight: the autopilot keeps flying over changing scenery, so steps measured at
            // different times would differ by position, not by feature. Rendering continues.
            GetTree().Paused = true;
            GD.Print("[gpu-sweep] simulation paused: fixed view for every step");
        }

        _apply(_steps[_index].Args);
        _phase = Phase.Settle;
        _phaseStart = now;
    }

    private void SaveShot()
    {
        if (_shotsDir is null)
        {
            return;
        }

        string dir = System.IO.Path.Combine(_shotsDir, _steps[_index].Name);
        System.IO.Directory.CreateDirectory(dir);
        Image? image = GetViewport().GetTexture().GetImage();
        if (image is null || image.SavePng(System.IO.Path.Combine(dir, "f0001.png")) != Error.Ok)
        {
            GD.PushError($"[gpu-sweep] cannot save {dir}/f0001.png");
        }
    }

    private void Report()
    {
        SaveShot();
        GD.Print(string.Create(CultureInfo.InvariantCulture,
            $"[gpu-sweep] {_steps[_index].Name} gpu_p50={Percentile(_gpu, 0.5):F3} gpu_p95={Percentile(_gpu, 0.95):F3} frame_p50={Percentile(_frame, 0.5):F3} frames={_gpu.Count}"));
    }

    private static double Percentile(List<double> values, double p)
    {
        if (values.Count == 0)
        {
            return double.NaN;
        }

        double[] sorted = values.ToArray();
        Array.Sort(sorted);
        int rank = (int)Math.Ceiling(sorted.Length * p) - 1;
        return sorted[Math.Clamp(rank, 0, sorted.Length - 1)];
    }
}

/// <summary>Runs <see cref="GpuBudgetDiagnostics.Enforce"/> after everything else each frame.</summary>
internal sealed partial class GpuBudgetEnforcer : Node
{
    public GpuBudgetEnforcer()
    {
        Name = "GpuBudgetEnforcer";
        ProcessPriority = int.MaxValue;
        ProcessMode = ProcessModeEnum.Always;
    }

    public override void _Process(double delta) => GpuBudgetDiagnostics.Enforce();
}
