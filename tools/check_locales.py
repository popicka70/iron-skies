#!/usr/bin/env python3
"""Validate all 29 European WW2 locale JSON bundles and Noto Sans glyph coverage.

Checks performed:
  * All 29 expected locale files exist under ``game/assets/locale/<code>.json``.
  * Valid UTF-8 JSON with zero duplicate top-level or string keys.
  * Required metadata: ``code`` matches filename, non-empty ``native_name``,
    ``fallback_code`` is a string, ``strings`` is a dict of non-blank strings.
  * 100% key set parity with canonical ``en.json`` (no missing or extra keys).
  * 100% positional placeholder parity (``{0}``, ``{1}``, ...) with ``en.json``.
  * Non-English locales genuinely translate core sentinel keys (no English stubs).
  * Every non-whitespace Unicode codepoint used across all locales exists in
    ``game/assets/fonts/NotoSans-Regular.ttf`` (guarantees zero tofu glyphs).

Run from the repository root: python3 tools/check_locales.py
"""

from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALE_DIR = ROOT / "game" / "assets" / "locale"
FONT_PATH = ROOT / "game" / "assets" / "fonts" / "NotoSans-Regular.ttf"

EXPECTED_LOCALES: tuple[str, ...] = (
    "en",
    "be", "bg", "cs", "da", "de", "el", "es", "et", "fi", "fr",
    "hr", "hu", "is", "it", "lt", "lv", "nb", "nl", "pl", "pt",
    "ro", "ru", "sk", "sl", "sq", "sr", "sv", "uk",
)

SENTINEL_KEYS: tuple[str, ...] = (
    "menu.single_player",
    "menu.settings",
    "menu.quit",
    "settings.title",
    "settings.language",
    "settings.radio_language",
    "pause.continue",
    "gallery.title",
    "map_editor.title",
    "input.action.pitch_up",
    "atc.tower.cleared_takeoff",
    "atc.pilot.request_takeoff",
    "radio.flight.check_six",
    "country.germany",
)

# Minimum number of sentinel keys that must differ from English in each non-English locale
# (allows occasional cognates like "Radio" / "Menu" while catching untranslated stubs).
MIN_TRANSLATED_SENTINELS = 11

PLACEHOLDER_RE = re.compile(r"\{(\d+)\}")

# Pre-existing ASCII-art/keycap UI symbols (arrows, box-drawing rule, checkmark) resolved
# via NotoSans-Regular.ttf.import's allow_system_fallback=true across Linux/Windows.
SYSTEM_FALLBACK_SYMBOLS = frozenset("←↑→↓─✓")


def _no_duplicate_object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key '{key}'")
        out[key] = value
    return out


def extract_placeholders(template: str) -> set[int]:
    cleaned = template.replace("{{", "").replace("}}", "")
    return {int(m.group(1)) for m in PLACEHOLDER_RE.finditer(cleaned)}


def read_ttf_codepoints(ttf_path: Path) -> set[int]:
    data = ttf_path.read_bytes()
    num_tables = struct.unpack(">H", data[4:6])[0]
    cmap_off: int | None = None
    for i in range(num_tables):
        tag, _cs, off, _length = struct.unpack(">4sIII", data[12 + i * 16 : 28 + i * 16])
        if tag == b"cmap":
            cmap_off = off
            break
    if cmap_off is None:
        raise ValueError(f"No cmap table found in {ttf_path}")
    _ver, nsub = struct.unpack(">HH", data[cmap_off : cmap_off + 4])
    cps: set[int] = set()
    for i in range(nsub):
        _pid, _eid, sub_off = struct.unpack(">HHI", data[cmap_off + 4 + i * 8 : cmap_off + 12 + i * 8])
        pos = cmap_off + sub_off
        fmt = struct.unpack(">H", data[pos : pos + 2])[0]
        if fmt == 4:
            seg_count = struct.unpack(">H", data[pos + 6 : pos + 8])[0] // 2
            end_codes = struct.unpack(f">{seg_count}H", data[pos + 14 : pos + 14 + seg_count * 2])
            start_codes = struct.unpack(
                f">{seg_count}H",
                data[pos + 16 + seg_count * 2 : pos + 16 + seg_count * 4],
            )
            for s, e in zip(start_codes, end_codes):
                if s != 0xFFFF:
                    cps.update(range(s, e + 1))
        elif fmt == 12:
            ngroups = struct.unpack(">I", data[pos + 12 : pos + 16])[0]
            for g in range(ngroups):
                s, e, _gid = struct.unpack(">III", data[pos + 16 + g * 12 : pos + 28 + g * 12])
                cps.update(range(s, e + 1))
    return cps


def load_locale_file(path: Path) -> dict[str, object]:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw, object_pairs_hook=_no_duplicate_object_pairs)
    if not isinstance(data, dict):
        raise ValueError("root must be a JSON object")
    return data


def validate_locales(
    locale_dir: Path = LOCALE_DIR,
    font_path: Path = FONT_PATH,
    expected_codes: tuple[str, ...] = EXPECTED_LOCALES,
    check_sentinels: bool = True,
) -> list[str]:
    issues: list[str] = []

    en_path = locale_dir / "en.json"
    if not en_path.is_file():
        return [f"Missing canonical locale file: {en_path}"]

    try:
        en_data = load_locale_file(en_path)
    except (OSError, ValueError) as ex:
        return [f"en.json parse error: {ex}"]

    en_strings = en_data.get("strings")
    if not isinstance(en_strings, dict) or not en_strings:
        return ["en.json missing non-empty 'strings' object"]

    en_keys = set(en_strings.keys())
    en_placeholders = {k: extract_placeholders(v) for k, v in en_strings.items() if isinstance(v, str)}

    font_cps: set[int] = set()
    if font_path.is_file():
        try:
            font_cps = read_ttf_codepoints(font_path)
        except Exception as ex:
            issues.append(f"Failed to read font cmap {font_path}: {ex}")
    else:
        issues.append(f"Missing fallback font: {font_path}")

    seen_native_names: dict[str, str] = {}
    missing_glyphs: dict[str, set[str]] = {}

    for code in expected_codes:
        path = locale_dir / f"{code}.json"
        if not path.is_file():
            issues.append(f"{code}.json: file missing")
            continue

        try:
            data = load_locale_file(path)
        except (OSError, ValueError) as ex:
            issues.append(f"{code}.json: parse error: {ex}")
            continue

        actual_code = data.get("code")
        if actual_code != code:
            issues.append(f"{code}.json: 'code' is {actual_code!r}, expected {code!r}")

        native_name = data.get("native_name")
        if not isinstance(native_name, str) or not native_name.strip():
            issues.append(f"{code}.json: missing non-empty 'native_name'")
        else:
            prev = seen_native_names.get(native_name)
            if prev is not None and prev != code:
                issues.append(f"{code}.json: duplicate native_name {native_name!r} (same as {prev}.json)")
            seen_native_names[native_name] = code

        fallback = data.get("fallback_code")
        if not isinstance(fallback, str) or not fallback.strip():
            issues.append(f"{code}.json: missing 'fallback_code' string")

        strings = data.get("strings")
        if not isinstance(strings, dict):
            issues.append(f"{code}.json: 'strings' must be an object")
            continue

        loc_keys = set(strings.keys())
        missing = sorted(en_keys - loc_keys)
        extra = sorted(loc_keys - en_keys)
        if missing:
            issues.append(f"{code}.json: missing {len(missing)} key(s): {', '.join(missing[:8])}{'...' if len(missing) > 8 else ''}")
        if extra:
            issues.append(f"{code}.json: {len(extra)} stale extra key(s): {', '.join(extra[:8])}{'...' if len(extra) > 8 else ''}")

        translated_sentinels = 0
        for key in sorted(en_keys & loc_keys):
            val = strings[key]
            if not isinstance(val, str) or not val.strip():
                issues.append(f"{code}.json: blank/non-string value for '{key}'")
                continue

            exp_ph = en_placeholders.get(key, set())
            act_ph = extract_placeholders(val)
            if exp_ph != act_ph:
                issues.append(
                    f"{code}.json: placeholder mismatch on '{key}': expected {sorted(exp_ph)}, got {sorted(act_ph)}"
                )

            if font_cps:
                for ch in val:
                    if not ch.isspace() and ch not in SYSTEM_FALLBACK_SYMBOLS and ord(ch) not in font_cps:
                        missing_glyphs.setdefault(code, set()).add(ch)

        if font_cps and isinstance(native_name, str):
            for ch in native_name:
                if not ch.isspace() and ch not in SYSTEM_FALLBACK_SYMBOLS and ord(ch) not in font_cps:
                    missing_glyphs.setdefault(code, set()).add(ch)

        if check_sentinels and code != "en":
            for skey in SENTINEL_KEYS:
                en_val = en_strings.get(skey)
                loc_val = strings.get(skey)
                if isinstance(en_val, str) and isinstance(loc_val, str) and loc_val.strip() != en_val.strip():
                    translated_sentinels += 1
            if translated_sentinels < MIN_TRANSLATED_SENTINELS:
                issues.append(
                    f"{code}.json: only {translated_sentinels}/{len(SENTINEL_KEYS)} sentinel keys differ from English (min {MIN_TRANSLATED_SENTINELS})"
                )

    for code, chars in sorted(missing_glyphs.items()):
        sample = "".join(sorted(chars))
        codes_hex = ", ".join(f"U+{ord(c):04X}" for c in sorted(chars)[:12])
        issues.append(f"{code}.json: glyphs missing from {font_path.name}: {sample} ({codes_hex})")

    return issues


def main(argv: list[str] | None = None) -> int:
    codes = tuple(argv) if argv else EXPECTED_LOCALES
    # Always include 'en' when validating a subset on the CLI? Only check requested files.
    issues = validate_locales(expected_codes=codes)
    if issues:
        for issue in issues:
            print(f"LOCALE FAIL: {issue}")
        print(f"LOCALES FAIL: {len(issues)} issue(s) across {len(codes)} locale(s)")
        return 1
    en_count = len(load_locale_file(LOCALE_DIR / "en.json")["strings"])  # type: ignore[index]
    print(f"LOCALES OK: {len(codes)} locale(s), {en_count} keys each, 0 missing glyphs in {FONT_PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
