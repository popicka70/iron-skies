"""Regression guards for in-flight frame-pacing and city-LOD stutter fixes.

Every invariant checked here failed on main before the 2027-01-01 stutter fix pass:
- Hot-path FX and airfield MultiMeshes must not call SetInstanceTransform() (triggers
  Forward+ _multimesh_make_local -> RD::buffer_get_data() GPU stalls).
- Cockpit dial/needle/lamp updates must keep EmissionEnabled = true and modulate
  EmissionEnergyMultiplier instead of toggling EmissionEnabled (triggers mid-flight
  Vulkan shader specialization compiles).
- RenderOrigin must keep rebase hysteresis and suppress StreamBudget across rebases;
  background streamers must honour StreamBudget.IsRebaseSuppressed.
- WaterwayStreamer must keep eviction hysteresis, sliced chunk uploads, and explicit
  MeshRelease.ReleaseOwnedGeometry on eviction.
- FrameWrappers.SceneOf must cache the scene wrapper per RenderData, and
  BakedUrbanLodCache must hand off Images without LOH GetData() copies.
"""

from __future__ import annotations

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "game" / "scripts"


def read_script(rel_path: str) -> str:
    return (SCRIPTS / rel_path).read_text(encoding="utf-8")


class FlightStutterGuardTests(unittest.TestCase):
    def test_no_set_instance_transform_in_converted_fx_and_airfield_paths(self) -> None:
        protected = [
            "AircraftVisibilityFx.cs",
            "WheelGroundFx.cs",
            "FleetContrailFx.cs",
            "SpitfireCombatFx.cs",
            "SpitfireCombatFx.Weapons.cs",
            "SpitfireCombatFx.Muzzles.cs",
            "AircraftVisual.Lights.cs",
            "AircraftVisual.UpdatesAndDamage.cs",
            "World/Airfield.StreamingModels.cs",
        ]
        offenders: list[str] = []
        for rel in protected:
            text = read_script(rel)
            if re.search(r"\bSetInstanceTransform\s*\(", text):
                offenders.append(rel)
        self.assertEqual(
            offenders,
            [],
            f"Use MultiMeshBulkUpload instead of SetInstanceTransform in: {offenders}",
        )

    def test_no_per_frame_multimesh_buffer_property_in_visibility_or_contrails(self) -> None:
        for rel in ("AircraftVisibilityFx.cs", "FleetContrailFx.cs"):
            text = read_script(rel)
            self.assertIsNone(
                re.search(r"\.Buffer\s*=", text),
                f"{rel} must upload via RenderingServer.MultimeshSetBuffer (MultiMeshBulkUpload)",
            )

    def test_cockpits_never_toggle_emission_enabled_at_runtime(self) -> None:
        cockpit_files = [
            "SpitfireCockpit.cs",
            "FighterCockpit.cs",
            "SpitfireMk14Cockpit.cs",
            "TempestCockpit.cs",
        ]
        bad: list[str] = []
        for rel in cockpit_files:
            for lineno, line in enumerate(read_script(rel).splitlines(), start=1):
                m = re.search(r"EmissionEnabled\s*=\s*([^;,]+)", line)
                if m and m.group(1).strip() != "true":
                    bad.append(f"{rel}:{lineno}: {line.strip()}")
        self.assertEqual(
            bad,
            [],
            "Keep EmissionEnabled = true at creation and modulate EmissionEnergyMultiplier:\n"
            + "\n".join(bad),
        )

    def test_render_origin_hysteresis_and_rebase_budget_suppression(self) -> None:
        ro = read_script("World/RenderOrigin.cs")
        self.assertIn("HysteresisMeters", ro)
        self.assertIn("RebaseThresholdMeters", ro)

        sb = read_script("World/StreamBudget.cs")
        m = re.search(r"FrameBudgetMilliseconds\s*=\s*([0-9.]+)", sb)
        self.assertIsNotNone(m, "StreamBudget.FrameBudgetMilliseconds missing")
        assert m is not None
        self.assertLessEqual(
            float(m.group(1)),
            3.5,
            "StreamBudget.FrameBudgetMilliseconds must stay <= 3.5 ms for 120-160 Hz displays",
        )
        self.assertIn("SuppressForRebase", sb)
        self.assertIn("IsRebaseSuppressed", sb)

        for rel in ("Main.Camera.cs", "MultiplayerMain.CameraAndHud.cs"):
            self.assertIn(
                "StreamBudget.SuppressForRebase",
                read_script(rel),
                f"{rel} must suppress streamer budget across non-forced origin rebases",
            )

        for rel in (
            "World/FarTerrainLod.cs",
            "World/WaterwayStreamer.cs",
            "World/AirfieldStreamer.cs",
            "World/GeodeticImagery.cs",
            "World/BakedUrbanLodCache.cs",
            "AircraftVisual.Preload.cs",
            "Main.LivingWorld.Air.Promotion.cs",
        ):
            self.assertIn(
                "StreamBudget.IsRebaseSuppressed",
                read_script(rel),
                f"{rel} must respect StreamBudget.IsRebaseSuppressed",
            )

    def test_waterway_streamer_hysteresis_slicing_and_geometry_release(self) -> None:
        ww = read_script("World/WaterwayStreamer.cs")
        self.assertIn("InKeepRange", ww)
        self.assertIn("WaterChunkMaxTriangles", ww)
        self.assertIn("MeshRelease.ReleaseOwnedGeometry", ww)

    def test_frame_wrappers_scene_cache_and_baked_lod_zero_loh_image_handoff(self) -> None:
        fw = read_script("World/FrameWrappers.cs")
        self.assertIn("s_sceneOwner", fw)

        lod = read_script("World/BakedUrbanLodCache.cs")
        self.assertNotIn(
            ".GetData()",
            lod,
            "BakedUrbanLodCache must hand off Image directly without LOH byte[] GetData() copies",
        )
        self.assertIn("focusHysteresisMeters", lod)


if __name__ == "__main__":
    unittest.main()
