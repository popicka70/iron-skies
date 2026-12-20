"""Unit tests enforcing pan-European locale completeness and Noto Sans glyph coverage."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check_locales  # noqa: E402


class LocalesValidationTests(unittest.TestCase):
    def test_expected_locale_count_is_29(self) -> None:
        self.assertEqual(len(check_locales.EXPECTED_LOCALES), 29)
        self.assertEqual(len(set(check_locales.EXPECTED_LOCALES)), 29)
        self.assertIn("en", check_locales.EXPECTED_LOCALES)

    def test_all_29_locales_and_font_glyphs_valid(self) -> None:
        issues = check_locales.validate_locales()
        self.assertEqual(issues, [], "\n".join(issues))


if __name__ == "__main__":
    unittest.main()
