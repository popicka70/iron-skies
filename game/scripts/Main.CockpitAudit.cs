using System;
using System.Collections.Generic;
using System.Globalization;
using Godot;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    /// <summary>One <c>--cockpit-audit</c> view: look angles plus a head offset (right, up, aft).</summary>
    private readonly record struct CockpitAuditView(
        string Name, double YawDeg, double PitchDeg, float RightM = 0.0f, float UpM = 0.0f, float AftM = 0.0f);

    /// <summary>
    /// Every direction the pilot can look in, up to the 145 degree neck limit, plus the corners of
    /// the head-tracking box, where the player sees past the edges of the cockpit parts.
    /// </summary>
    private static readonly CockpitAuditView[] CockpitAuditViews =
    {
        new("01-fwd", 0, -6),
        new("02-fwd-down", 0, -45),
        new("03-up", 0, 45),
        new("04-l45", 45, -10),
        new("05-r45", -45, -10),
        new("06-l90", 90, -10),
        new("07-r90", -90, -10),
        new("08-l90-down", 90, -50),
        new("09-r90-down", -90, -50),
        new("10-l145", 145, -5),
        new("11-r145", -145, -5),
        new("12-l145-down", 145, -48),
        new("13-r145-down", -145, -48),
        new("14-l145-up", 145, 40),
        new("15-lean-l-up", 0, -14, -0.11f, 0.08f, 0.0f),
        new("16-lean-r-up", 0, -14, 0.11f, 0.08f, 0.0f),
        new("17-lean-fwd-up", 0, -22, 0.0f, 0.08f, -0.14f),
        new("18-lean-l-out", 35, -35, -0.11f, 0.08f, -0.10f),
        new("19-lean-r-out", -35, -35, 0.11f, 0.08f, -0.10f),
        new("20-lean-l-back", 145, -25, -0.11f, 0.06f, -0.12f),
        new("21-lean-r-back", -145, -25, 0.11f, 0.06f, -0.12f),
    };

    private string? _cockpitAuditDir;
    private int _cockpitAuditStart = 240;
    private bool _cockpitAuditStarted;
    private Vector3 _cockpitAuditEyeOffset;

    private void ParseCockpitAuditOptions()
    {
        AircraftVisual.HullLinerDisabledForDiagnostics = HasUserFlag("--no-hull-liner");
        CockpitRigidView.DisabledForDiagnostics = HasUserFlag("--no-cockpit-rigid");
        _cockpitAuditDir = ReadUserOption("--cockpit-audit");
        if (_cockpitAuditDir is null)
        {
            return;
        }
        System.IO.Directory.CreateDirectory(_cockpitAuditDir);
        _lockCockpitLook = true;
        _hudVisible = false;
    }

    /// <summary>
    /// Captures each audit view twice: the normal frame, and the same view with every culled skin
    /// back face painted (<see cref="AircraftVisual.SetCockpitAuditBackfaces"/>). Prints the
    /// painted share of the second frame, which is the size of the hole seen from that pose.
    /// </summary>
    private async void RunCockpitAudit(string dir)
    {
        foreach (CockpitAuditView view in CockpitAuditViews)
        {
            _cockpitLook.SetImmediate(Mathf.DegToRad(view.YawDeg), Mathf.DegToRad(view.PitchDeg));
            _cockpitAuditEyeOffset = new Vector3(view.RightM, view.UpM, view.AftM);
            for (int pass = 0; pass < 2; pass++)
            {
                _aircraft.SetCockpitAuditBackfaces(pass == 1);
                for (int i = 0; i < 6; i++)
                {
                    await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                }

                Image image = GetViewport().GetTexture().GetImage();
                string path = System.IO.Path.Combine(dir, view.Name + (pass == 1 ? "-gaps.jpg" : ".jpg"));
                Error error = image.SaveJpg(path, 0.9f);
                if (error != Error.Ok)
                {
                    GD.PushError($"[cockpit-audit] {path}: {error}");
                    GetTree().Quit(1);
                    return;
                }
                if (pass == 1)
                {
                    (double hull, double other, double interior) = PaintedShare(image);
                    GD.Print(string.Create(CultureInfo.InvariantCulture,
                        $"[cockpit-audit] {_definition.Id} {view.Name} hull={hull * 100.0:F3}% unlined={other * 100.0:F3}% interior={interior * 100.0:F3}%"));
                }
            }
        }
        (List<string> lined, List<string> unlined) = _aircraft.CockpitHullPartReport();
        GD.Print($"[cockpit-audit] {_definition.Id} lined: {string.Join(", ", lined)}");
        GD.Print($"[cockpit-audit] {_definition.Id} not lined: {string.Join(", ", unlined)}");
        GD.Print($"[cockpit-audit] {_definition.Id} done: {dir}");
        GetTree().Quit();
    }

    private static (double Hull, double Other, double Interior) PaintedShare(Image image)
    {
        image.Convert(Image.Format.Rgb8);
        byte[] data = image.GetData();
        long hull = 0;
        long other = 0;
        long interior = 0;
        for (int i = 0; i + 2 < data.Length; i += 3)
        {
            int r = data[i];
            int g = data[i + 1];
            int b = data[i + 2];
            if (r > 170 && b > 170 && g < 130 && Math.Abs(r - b) < 40)
            {
                hull++;
            }
            // The tone curve makes pure green about (135, 215, 80).
            else if (g > 170 && g - r > 50 && g - b > 70)
            {
                other++;
            }
            else if (g > 170 && b > 170 && r < 140)
            {
                interior++;
            }
        }
        double pixels = Math.Max(1, data.Length / 3);
        return (hull / pixels, other / pixels, interior / pixels);
    }
}
