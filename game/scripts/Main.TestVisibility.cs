using System;
using System.Globalization;
using Godot;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game;

public partial class Main : Node3D
{
    private void FailVisibilityTest(string msg)
    {
        _visibilityTestDone = true;
        _quitAfterInit = true;
        GD.PushError($"[visibility-test] FAIL: {msg}");
        GetTree().Quit(1);
    }

    private void RunVisibilityTest()
    {
        _visibilityTestDone = true;
        if (_aircraftVisibility is null || _camera is null || _sun is null || _ground is null)
        {
            FailVisibilityTest("Missing AircraftVisibilityFx, camera, sun, or ground surface.");
            return;
        }

        AircraftVisibilityMode prevMode = GameSettings.AircraftVisibility;
        var probes = new AircraftVisual[4];
        try
        {
            for (int i = 0; i < probes.Length; i++)
            {
                var v = new AircraftVisual();
                v.Build("spitfire-mk9");
                AddChild(v);
                probes[i] = v;
            }

            double camE = _sim.State.Position.X;
            double camN = _sim.State.Position.Y;
            double camGround = _ground.HeightAt(camE, camN);
            double camAlt = camGround + 220.0;
            _camera.Fov = 72.0f;
            _camera.GlobalPosition = SimBridge.ToGodot(new Vec3(camE, camN, camAlt), _renderOrigin);
            _camera.LookAt(
                SimBridge.ToGodot(new Vec3(camE, camN + 2_000.0, camAlt), _renderOrigin),
                Vector3.Up);

            // Ensure clear sunlit conditions for deterministic silhouette, glint & ground shadow checks.
            _sun.LookAtFromPosition(Vector3.Zero, new Vector3(0.426f, -0.669f, -0.609f), Vector3.Up);
            Vector3 sunDir = _sun.GlobalTransform.Basis.Z.Normalized();

            // 1. Low-AGL close probe (60 m AGL, 180 m North): tests ground shadow & 1:1 ground clamp.
            double p0N = camN + 180.0;
            double p0Alt = _ground.HeightAt(camE, p0N) + 60.0;
            Vec3 p0Enu = new(camE, p0N, p0Alt);
            Transform3D p0Xform = SimBridge.ToGodot(Quat.Identity, p0Enu, _renderOrigin);

            // 2. Mid-range LOD2 overlap probe (900 m North, 600 m AGL).
            double p1N = camN + 900.0;
            double p1Alt = _ground.HeightAt(camE, p1N) + 600.0;
            Vec3 p1Enu = new(camE, p1N, p1Alt);
            Transform3D p1Xform = SimBridge.ToGodot(Quat.Identity, p1Enu, _renderOrigin);

            // 3. Tactical-range glint-aligned probe (2,800 m North, 800 m AGL).
            double p2N = camN + 2_800.0;
            double p2Alt = _ground.HeightAt(camE, p2N) + 800.0;
            Vec3 p2Enu = new(camE, p2N, p2Alt);
            Vector3 p2Godot = SimBridge.ToGodot(p2Enu, _renderOrigin);
            Vector3 toCam = (_camera.GlobalPosition - p2Godot).Normalized();
            Vector3 halfVec = (sunDir + toCam).Normalized();
            Vector3 right = halfVec.Cross(Vector3.Forward);
            if (right.LengthSquared() < 1e-4f)
            {
                right = halfVec.Cross(Vector3.Right);
            }
            right = right.Normalized();
            Vector3 back = right.Cross(halfVec).Normalized();
            Transform3D p2Xform = new(new Basis(right, halfVec, back), p2Godot);

            // 4. Far airborne probe (6,500 m North, 1,200 m AGL): tests far silhouette & Enhanced scale.
            double p3N = camN + 6_500.0;
            double p3Alt = _ground.HeightAt(camE, p3N) + 1_200.0;
            Vec3 p3Enu = new(camE, p3N, p3Alt);
            Transform3D p3Xform = SimBridge.ToGodot(Quat.Identity, p3Enu, _renderOrigin);

            void SubmitAll()
            {
                _aircraftVisibility.BeginFrame(
                    _camera, GetViewport(), _sun, 40_000.0, overcastOverride: 0.0f, nightOverride: 0.0f);
                _aircraftVisibility.SubmitAircraft("spitfire-mk9", 11.23, 9.12, p0Xform, p0Enu, _ground, _renderOrigin, false, false, probes[0]);
                _aircraftVisibility.SubmitAircraft("bf109-g6", 9.92, 9.07, p1Xform, p1Enu, _ground, _renderOrigin, false, false, probes[1]);
                _aircraftVisibility.SubmitAircraft("p51d-25", 11.28, 9.83, p2Xform, p2Enu, _ground, _renderOrigin, false, false, probes[2]);
                _aircraftVisibility.SubmitAircraft("b17g", 31.62, 22.78, p3Xform, p3Enu, _ground, _renderOrigin, false, false, probes[3]);
                _aircraftVisibility.EndFrame();
            }

            // Pass 1: Realistic (default)
            GameSettings.AircraftVisibility = AircraftVisibilityMode.Realistic;
            SubmitAll();
            int realSil = _aircraftVisibility.ActiveSilhouettes;
            int realGlint = _aircraftVisibility.ActiveGlints;
            int realShadow = _aircraftVisibility.ActiveGroundShadows;
            if (realSil < 2 || realGlint < 1 || realShadow < 1)
            {
                FailVisibilityTest($"Realistic expected sil>=2 glint>=1 shadow>=1, got sil={realSil} glint={realGlint} shadow={realShadow}.");
                return;
            }
            for (int i = 0; i < probes.Length; i++)
            {
                if (MathF.Abs(probes[i].Scale.X - 1.0f) > 1e-4f)
                {
                    FailVisibilityTest($"Realistic probe {i} scale expected 1.0, got {probes[i].Scale.X}.");
                    return;
                }
            }

            // Pass 2: Enhanced (bounded 3D mesh scaling on far airborne aircraft, 1.0 near ground/close)
            GameSettings.AircraftVisibility = AircraftVisibilityMode.Enhanced;
            SubmitAll();
            int enhSil = _aircraftVisibility.ActiveSilhouettes;
            int enhGlint = _aircraftVisibility.ActiveGlints;
            int enhShadow = _aircraftVisibility.ActiveGroundShadows;
            float closeScale = probes[0].Scale.X;
            float farScale = probes[3].Scale.X;
            if (enhSil < 2 || enhGlint < 1 || enhShadow < 1)
            {
                FailVisibilityTest($"Enhanced expected sil>=2 glint>=1 shadow>=1, got sil={enhSil} glint={enhGlint} shadow={enhShadow}.");
                return;
            }
            if (MathF.Abs(closeScale - 1.0f) > 1e-4f || farScale <= 1.40f || farScale > 1.56f)
            {
                FailVisibilityTest($"Enhanced scale check failed: close={closeScale:F3} far={farScale:F3}.");
                return;
            }

            // Pass 3: Off (all layers zeroed, 3D mesh scales reset to 1.0)
            GameSettings.AircraftVisibility = AircraftVisibilityMode.Off;
            SubmitAll();
            if (_aircraftVisibility.ActiveSilhouettes != 0
                || _aircraftVisibility.ActiveGlints != 0
                || _aircraftVisibility.ActiveGroundShadows != 0)
            {
                FailVisibilityTest(
                    $"Off expected 0/0/0, got {_aircraftVisibility.ActiveSilhouettes}/{_aircraftVisibility.ActiveGlints}/{_aircraftVisibility.ActiveGroundShadows}.");
                return;
            }
            for (int i = 0; i < probes.Length; i++)
            {
                if (MathF.Abs(probes[i].Scale.X - 1.0f) > 1e-4f)
                {
                    FailVisibilityTest($"Off probe {i} scale did not reset to 1.0 (got {probes[i].Scale.X}).");
                    return;
                }
            }

            GD.Print(string.Create(
                CultureInfo.InvariantCulture,
                $"[visibility-test] PASS realistic=({realSil},{realGlint},{realShadow}) enhanced=({enhSil},{enhGlint},{enhShadow}) farScale={farScale:F2} off=(0,0,0)"));
            _quitAfterInit = true;
            GetTree().Quit(0);
        }
        finally
        {
            GameSettings.AircraftVisibility = prevMode;
            for (int i = 0; i < probes.Length; i++)
            {
                if (probes[i] is not null && IsInstanceValid(probes[i]))
                {
                    RemoveChild(probes[i]);
                    probes[i].Free();
                }
            }
        }
    }
}
