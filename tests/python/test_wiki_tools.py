"""Unit tests for tools/wiki_for_paths.py and tools/check_docs.py."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import check_docs  # noqa: E402
import wiki_for_paths  # noqa: E402


class WikiForPathsTests(unittest.TestCase):
    def test_glob_matches_recursive_and_wildcard(self) -> None:
        self.assertTrue(wiki_for_paths.glob_matches("*", "game/scripts/Main.cs"))
        self.assertTrue(
            wiki_for_paths.glob_matches(
                "src/IronSkies.FlightModel/Dynamics/**",
                "src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs",
            )
        )
        self.assertTrue(
            wiki_for_paths.glob_matches(
                "tools/blender/build_*cockpit*.py",
                "tools/blender/build_fw190d9_cockpit.py",
            )
        )
        self.assertFalse(
            wiki_for_paths.glob_matches(
                "game/scripts/HudMessagePolicy.cs",
                "game/scripts/Main.cs",
            )
        )

    def test_find_wiki_matches_prioritizes_specific_pages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wiki_dir = root / "docs" / "wiki"
            wiki_dir.mkdir(parents=True)
            (wiki_dir / "INDEX.md").write_text("# Index\n", encoding="utf-8")
            (wiki_dir / "owner-preferences.md").write_text(
                "---\nupdated: 2026-12-12\ncovers:\n  - \"*\"\n---\n# Owner\n",
                encoding="utf-8",
            )
            (wiki_dir / "camera-and-hud.md").write_text(
                "---\nupdated: 2026-12-12\ncovers:\n  - game/scripts/Camera*.cs\nrelated_adrs:\n  - \"0006\"\n---\n# Camera\n",
                encoding="utf-8",
            )

            matches = wiki_for_paths.find_wiki_matches(
                root, ["game/scripts/CameraCinemaModel.cs"]
            )
            self.assertEqual(
                [m["page"] for m in matches],
                ["docs/wiki/camera-and-hud.md", "docs/wiki/owner-preferences.md"],
            )
            self.assertEqual(matches[0]["related_adrs"], ["0006"])


class CheckDocsTests(unittest.TestCase):
    def _seed_minimal_repo(self, root: Path) -> None:
        (root / "AGENTS.md").write_text(
            "# Agents\n\nSee [Index](docs/wiki/INDEX.md).\n", encoding="utf-8"
        )
        (root / "docs" / "wiki").mkdir(parents=True)
        (root / "docs" / "specs").mkdir(parents=True)
        (root / "docs" / "adr").mkdir(parents=True)
        (root / "docs" / "wiki" / "INDEX.md").write_text(
            "# Index\n- [Topic](topic.md)\n", encoding="utf-8"
        )
        (root / "docs" / "wiki" / "topic.md").write_text(
            "---\nupdated: 2026-12-12\ncovers:\n  - src/**\n---\n# Topic\n",
            encoding="utf-8",
        )
        (root / "docs" / "specs" / "README.md").write_text(
            "# Specs\n- [0001](0001-demo.md)\n", encoding="utf-8"
        )
        (root / "docs" / "specs" / "0001-demo.md").write_text(
            "# 0001\n", encoding="utf-8"
        )
        (root / "docs" / "adr" / "README.md").write_text(
            "# ADRs\n- [0001](0001-demo.md)\n", encoding="utf-8"
        )
        (root / "docs" / "adr" / "0001-demo.md").write_text(
            "# ADR-0001\n", encoding="utf-8"
        )

    def test_clean_tree_passes_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root)
            self.assertEqual(check_docs.check_docs(root), [])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(check_docs.main(["--root", str(root)]), 0)
            self.assertIn("DOCS OK", buf.getvalue())

    def test_duplicate_number_fails_even_as_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root)
            for name in ("0002-a.md", "0002-b.md"):
                (root / "docs" / "specs" / name).write_text("# 0002\n", encoding="utf-8")
            index = root / "docs" / "specs" / "README.md"
            index.write_text(index.read_text() + "0002-a.md 0002-b.md\n", encoding="utf-8")
            self.assertEqual([i.kind for i in check_docs.check_docs(root)], ["duplicate-number"])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(check_docs.main(["--root", str(root), "--warn-only"]), 1)
            self.assertIn("[duplicate-number]", buf.getvalue())

    def test_detects_broken_link_orphans_frontmatter_and_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root)
            (root / "docs" / "specs" / "0002-orphan.md").write_text(
                "# 0002\nSee [Missing](does-not-exist.md).\n", encoding="utf-8"
            )
            (root / "docs" / "adr" / "0002-orphan.md").write_text(
                "# ADR-0002\n", encoding="utf-8"
            )
            (root / "docs" / "wiki" / "bad.md").write_text(
                "# Missing frontmatter\n" + ("line\n" * 260), encoding="utf-8"
            )

            issues = check_docs.check_docs(root)
            kinds = {i.kind for i in issues}
            self.assertIn("broken-link", kinds)
            self.assertIn("orphan-spec", kinds)
            self.assertIn("orphan-adr", kinds)
            self.assertIn("orphan-wiki", kinds)
            self.assertIn("line-budget", kinds)
            self.assertIn("frontmatter", kinds)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(check_docs.main(["--root", str(root)]), 1)
                self.assertEqual(check_docs.main(["--root", str(root), "--warn-only"]), 0)
            self.assertIn("DOCS FAIL", buf.getvalue())
            self.assertIn("DOCS WARN", buf.getvalue())

    def test_detects_missing_playbook_file_map_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root)
            (root / "src" / "World").mkdir(parents=True)
            (root / "src" / "World" / "Real.cs").write_text("// ok\n", encoding="utf-8")
            (root / "docs" / "demo-playbook.md").write_text(
                "# Demo\n\n"
                "## 2. File map\n\n"
                "| Concern | File |\n"
                "| --- | --- |\n"
                "| Real | `src/World/Real.cs` |\n"
                "| Template | `tools/era/<region>.toml` |\n"
                "| Moved | `game/scripts/World/Moved.cs` |\n\n"
                "## 3. Notes\n\n"
                "| Not a map | `game/scripts/World/Ignored.cs` |\n",
                encoding="utf-8",
            )
            issues = check_docs.check_docs(root)
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0].kind, "missing-file-map-path")
            self.assertIn("game/scripts/World/Moved.cs", issues[0].detail)


if __name__ == "__main__":
    unittest.main()
