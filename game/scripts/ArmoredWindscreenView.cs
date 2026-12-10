using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

/// <summary>
/// Render-only optical eye-point compensation for the thick flat armoured windscreen
/// (docs/research/armored-windscreen-refraction.md). A plane-parallel slab displaces every
/// ray sideways without bending it, so the world seen through the armour glass is exactly
/// the world seen from an eye displaced by the slab's lateral ray shift. The caller moves
/// the cockpit camera by <see cref="Evaluate"/>'s offset and moves the cockpit interior
/// by the same offset (<see cref="AircraftVisual.SetCockpitPanelOffset"/>), so the
/// interior, the gunsight reticle and the instruments stay exactly where the bare eye sees
/// them while the cowling, terrain and targets beyond the glass are seen through the
/// periscope. Zero extra draw calls; the simulation is untouched.
/// <para>The pane plane comes from the cockpit's own <c>ArmourPane</c> mesh (measured
/// once per cockpit instance); thickness and refractive index from
/// <see cref="ArmoredWindscreenOptics.TryGetSpec"/>. All vectors are in the aircraft
/// visual's local frame (+X right, +Y up, −Z forward).</para>
/// </summary>
internal sealed class ArmoredWindscreenView
{
    private static readonly Vec3 Forward = new(0.0, 0.0, -1.0);
    private static readonly Vec3 Lateral = new(1.0, 0.0, 0.0);

    private string? _specAircraftId;
    private bool _hasSpec;
    private ArmoredWindscreenSpec _spec;
    private Node3D? _measuredRoot;
    private ArmoredWindscreenPane _pane;

    /// <summary>Last evaluated shift (for diagnostics).</summary>
    public ArmoredWindscreenEyeShift LastShift { get; private set; }

    /// <summary>
    /// Returns the eye displacement in the aircraft visual's local frame, or zero when the
    /// setting is off, the aircraft has no armoured windscreen, no hero cockpit is shown or
    /// the view does not pass through the pane.
    /// </summary>
    public Vector3 Evaluate(AircraftVisual visual, string aircraftId, Vector3 eyeLocal, Vector3 lookLocal)
    {
        LastShift = ArmoredWindscreenEyeShift.None;
        if (!GameSettings.ArmoredGlassRefractionEnabled)
        {
            return Vector3.Zero;
        }

        if (!string.Equals(_specAircraftId, aircraftId, StringComparison.Ordinal))
        {
            _specAircraftId = aircraftId;
            _hasSpec = ArmoredWindscreenOptics.TryGetSpec(aircraftId, out _spec);
            _measuredRoot = null;
        }

        if (!_hasSpec || visual.ActiveCockpitRoot is not { } root)
        {
            return Vector3.Zero;
        }

        if (!ReferenceEquals(root, _measuredRoot))
        {
            _measuredRoot = root;
            _pane = MeasurePane(root, _spec);
        }

        if (!_pane.IsValid)
        {
            return Vector3.Zero;
        }

        LastShift = ArmoredWindscreenOptics.ComputeEyeShift(
            _pane, _spec,
            new Vec3(eyeLocal.X, eyeLocal.Y, eyeLocal.Z),
            new Vec3(lookLocal.X, lookLocal.Y, lookLocal.Z));
        Vec3 o = LastShift.Offset;
        return new Vector3((float)o.X, (float)o.Y, (float)o.Z);
    }

    private static ArmoredWindscreenPane MeasurePane(Node3D root, in ArmoredWindscreenSpec spec)
    {
        if (root.FindChild("ArmourPane", true, false) is not MeshInstance3D mesh || mesh.Mesh is null)
        {
            GD.PushWarning($"[cockpit] {spec.AircraftId}: no ArmourPane mesh; armoured glass refraction off.");
            return default;
        }

        // Pane vertices in the cockpit root's rest frame (= aircraft visual frame; the root's own
        // Position is the transient panel offset and is deliberately excluded).
        Transform3D toRoot = Transform3D.Identity;
        for (Node? n = mesh; n is not null && n != root; n = n.GetParent())
        {
            if (n is Node3D n3)
            {
                toRoot = n3.Transform * toRoot;
            }
        }

        Vector3[] faces = mesh.Mesh.GetFaces();
        var triangles = new Vec3[faces.Length];
        for (int i = 0; i < faces.Length; i++)
        {
            Vector3 p = toRoot * faces[i];
            triangles[i] = new Vec3(p.X, p.Y, p.Z);
        }

        ArmoredWindscreenPane pane = ArmoredWindscreenOptics.FitPane(triangles, Forward, Lateral);
        if (!pane.IsValid)
        {
            GD.PushWarning($"[cockpit] {spec.AircraftId}: ArmourPane is degenerate; armoured glass refraction off.");
            return default;
        }

        double rake = pane.RakeFromVerticalDeg(new Vec3(0.0, 1.0, 0.0));
        double levelShift = ArmoredWindscreenOptics.LateralShift(spec, rake * DeterministicMath.DegToRad);
        GD.Print(string.Format(
            CultureInfo.InvariantCulture,
            "[cockpit] armoured windscreen {0}: rake {1:F1} deg (ref {2:F1}), glass {3:F1} mm n={4:F2}{5}, level-sight shift {6:F1} mm",
            spec.AircraftId, rake, spec.ReferenceRakeDeg, spec.GlassThicknessM * 1000.0, spec.GlassIndex,
            spec.OuterPlyThicknessM > 0.0
                ? string.Format(CultureInfo.InvariantCulture, " + {0:F1} mm n={1:F2}", spec.OuterPlyThicknessM * 1000.0, spec.OuterPlyIndex)
                : string.Empty,
            levelShift * 1000.0));
        if (System.Math.Abs(rake - spec.ReferenceRakeDeg) > 3.0)
        {
            GD.PushWarning(string.Format(
                CultureInfo.InvariantCulture,
                "[cockpit] {0}: ArmourPane rake {1:F1} deg differs from the reference {2:F1} deg; update ArmoredWindscreenOptics.",
                spec.AircraftId, rake, spec.ReferenceRakeDeg));
        }

        return pane;
    }
}
