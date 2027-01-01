#!/usr/bin/env python3
"""Static lint checks for Godot 4 shaders under game/.

Rejects `return` statements directly inside `void fragment() { ... }` blocks of
`shader_type spatial;` shaders, which fail at runtime in Godot 4 without a
build-time error.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHADERS_ROOT = ROOT / "game"


def _strip_comments_keep_lines(src: str) -> str:
    src = re.sub(
        r"/\*.*?\*/",
        lambda m: "\n" * m.group(0).count("\n"),
        src,
        flags=re.S,
    )
    return re.sub(r"//[^\n]*", "", src)


def find_spatial_fragment_returns(src: str) -> list[int]:
    """Return 1-indexed line numbers of `return` directly inside spatial `fragment()`."""
    cleaned = _strip_comments_keep_lines(src)
    if not re.search(r"\bshader_type\s+spatial\s*;", cleaned):
        return []
    hits: list[int] = []
    for match in re.finditer(r"\bvoid\s+fragment\s*\(\s*\)\s*\{", cleaned):
        idx = match.end()
        depth = 1
        while idx < len(cleaned) and depth > 0:
            ch = cleaned[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        body = cleaned[match.end() : idx - 1]
        base_line = cleaned[: match.end()].count("\n") + 1
        for ret_match in re.finditer(r"\breturn\b[^;]*;", body):
            hits.append(base_line + body[: ret_match.start()].count("\n"))
    return hits


class ShaderLintTests(unittest.TestCase):
    def test_no_spatial_fragment_early_returns(self) -> None:
        files = sorted(SHADERS_ROOT.rglob("*.gdshader"))
        self.assertGreater(len(files), 0, "expected .gdshader files under game/")
        offenders: list[str] = []
        for path in files:
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = find_spatial_fragment_returns(text)
            if lines:
                rel = path.relative_to(ROOT)
                offenders.append(f"{rel}: lines {lines}")
        self.assertEqual(
            offenders,
            [],
            "Godot 4 spatial shaders must not use `return` inside fragment():\n"
            + "\n".join(offenders),
        )

    def test_detector_catches_fragment_return_and_ignores_helpers_or_comments(self) -> None:
        bad = """
shader_type spatial;
void fragment() {
    if (UV.x < 0.1) {
        return;
    }
    ALBEDO = vec3(1.0);
}
"""
        self.assertEqual(find_spatial_fragment_returns(bad), [5])

        good = """
shader_type spatial;
float helper(float x) {
    if (x < 0.0) {
        return 0.0;
    }
    return x;
}
void fragment() {
    // return; inside a comment is fine
    /* return; inside a block comment is fine */
    if (UV.x < 0.01) {
        discard;
    }
    ALBEDO = vec3(helper(UV.x));
}
"""
        self.assertEqual(find_spatial_fragment_returns(good), [])


if __name__ == "__main__":
    unittest.main()
