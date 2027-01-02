#!/usr/bin/env python3
"""Static lint checks for Godot 4 shaders under game/.

1. Rejects `return` statements directly inside `void fragment() { ... }` blocks of
   `shader_type spatial;` shaders, which fail at runtime in Godot 4 without a
   build-time error.
2. Rejects function parameters in `.gdshader` or transitively `#include`d
   `.gdshaderinc` files that shadow any `uniform` visible in the shader
   (`SHADER ERROR: Redefinition of '<uniform>'`, which Godot reports on stderr
   while still exiting 0).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHADERS_ROOT = ROOT / "game"
UNIFORM_RE = re.compile(
    r"^\s*(?:(?:global|instance)\s+)?uniform\s+(?:(?:highp|mediump|lowp)\s+)?[A-Za-z_]\w*\s+([A-Za-z_]\w*)\b",
    re.M,
)
INCLUDE_RE = re.compile(r'^\s*#include\s+"([^"]+)"', re.M)
FUNC_DEF_RE = re.compile(r"\b([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{", re.S)
NON_FUNC_KEYWORDS = frozenset({"if", "for", "while", "switch", "else", "return", "struct"})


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


def _resolve_include(base: Path, include_target: str, shaders_root: Path = SHADERS_ROOT) -> Path | None:
    if include_target.startswith("res://"):
        candidate = shaders_root / include_target.removeprefix("res://")
    else:
        candidate = (base.parent / include_target).resolve()
    return candidate if candidate.is_file() else None


def _collect_includes(path: Path, shaders_root: Path = SHADERS_ROOT, seen: set[Path] | None = None) -> list[Path]:
    seen = set() if seen is None else seen
    found: list[Path] = []
    cleaned = _strip_comments_keep_lines(path.read_text(encoding="utf-8", errors="replace"))
    for match in INCLUDE_RE.finditer(cleaned):
        inc = _resolve_include(path, match.group(1), shaders_root)
        if inc is not None and inc not in seen:
            seen.add(inc)
            found.append(inc)
            found.extend(_collect_includes(inc, shaders_root, seen))
    return found


def find_uniform_shadowing_params(
    src: str,
    uniforms: set[str],
) -> list[tuple[int, str, str]]:
    """Return `(line, func_name, param_name)` where a function parameter shadows a uniform."""
    cleaned = _strip_comments_keep_lines(src)
    hits: list[tuple[int, str, str]] = []
    for match in FUNC_DEF_RE.finditer(cleaned):
        ret_ty, fn, params = match.group(1), match.group(2), match.group(3)
        if ret_ty in NON_FUNC_KEYWORDS:
            continue
        base_line = cleaned[: match.start()].count("\n") + 1
        for raw_param in params.split(","):
            param = re.sub(r"\[[^\]]*\]", "", raw_param).strip()
            if not param or param == "void":
                continue
            tokens = param.split()
            if len(tokens) >= 2 and re.fullmatch(r"[A-Za-z_]\w*", tokens[-1]) and tokens[-1] in uniforms:
                hits.append((base_line, fn, tokens[-1]))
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

    def test_no_shader_or_include_param_shadows_uniform(self) -> None:
        files = sorted(SHADERS_ROOT.rglob("*.gdshader"))
        self.assertGreater(len(files), 0, "expected .gdshader files under game/")
        offenders: list[str] = []
        for shader in files:
            shader_src = shader.read_text(encoding="utf-8", errors="replace")
            includes = _collect_includes(shader)
            uniforms = set(UNIFORM_RE.findall(_strip_comments_keep_lines(shader_src)))
            inc_texts: list[tuple[Path, str]] = []
            for inc in includes:
                inc_src = inc.read_text(encoding="utf-8", errors="replace")
                inc_texts.append((inc, inc_src))
                uniforms |= set(UNIFORM_RE.findall(_strip_comments_keep_lines(inc_src)))
            for line, fn, param in find_uniform_shadowing_params(shader_src, uniforms):
                offenders.append(f"{shader.relative_to(ROOT)}:{line} {fn}() param '{param}' shadows uniform")
            for inc, inc_src in inc_texts:
                for line, fn, param in find_uniform_shadowing_params(inc_src, uniforms):
                    offenders.append(
                        f"{inc.relative_to(ROOT)}:{line} {fn}() param '{param}' shadows uniform "
                        f"in {shader.relative_to(ROOT)}"
                    )
        self.assertEqual(
            offenders,
            [],
            "Godot 4 shader/include function parameters must not shadow shader uniforms:\n"
            + "\n".join(offenders),
        )

    def test_uniform_shadowing_detector_catches_redefinition_and_allows_prefixed_params(self) -> None:
        shader = """
shader_type spatial;
uniform float wind_speed = 5.0;
global uniform highp vec3 sun_dir;
instance uniform float wear;
"""
        uniforms = set(UNIFORM_RE.findall(_strip_comments_keep_lines(shader)))
        self.assertEqual(uniforms, {"wind_speed", "sun_dir", "wear"})

        bad_inc = """
float compute_wave(vec2 uv, float wind_speed, in vec3 sun_dir) {
    return uv.x * wind_speed + sun_dir.y;
}
"""
        self.assertEqual(
            find_uniform_shadowing_params(bad_inc, uniforms),
            [(2, "compute_wave", "wind_speed"), (2, "compute_wave", "sun_dir")],
        )

        good_inc = """
// wind_speed in comment is ignored
float compute_wave(vec2 uv, float p_wind_speed, in vec3 p_sun_dir) {
    if (p_wind_speed > 0.0) {
        return uv.x * p_wind_speed + p_sun_dir.y;
    }
    return 0.0;
}
"""
        self.assertEqual(find_uniform_shadowing_params(good_inc, uniforms), [])


if __name__ == "__main__":
    unittest.main()
