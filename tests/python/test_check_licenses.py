"""Tests for the ADR-0015 guard in tools/check_licenses.py."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_licenses  # noqa: E402


class AssetLicenceGuardTests(unittest.TestCase):
    def test_plain_cc_by_is_flagged(self):
        self.assertTrue(check_licenses.declares_plain_cc_by(
            "Licence: Creative Commons Attribution 4.0 International (CC BY 4.0)"))

    def test_share_alike_exception_is_allowed(self):
        self.assertFalse(check_licenses.declares_plain_cc_by(
            "Licence: Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)"))

    def test_protected_notice_is_allowed(self):
        self.assertFalse(check_licenses.declares_plain_cc_by(
            "All rights reserved. Licence: LICENSE-ASSETS.md (ADR-0015)."))

    def test_violations_skip_third_party_reference_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            own = root / "game/assets/aircraft/x"
            third = root / "art/reference-models/y"
            own.mkdir(parents=True)
            third.mkdir(parents=True)
            text = "Licensed under the Creative Commons Attribution 4.0 International licence"
            (own / "LICENSE").write_text(text)
            (third / "LICENSE.txt").write_text(text)
            self.assertEqual(check_licenses.own_licence_violations(root),
                             ["game/assets/aircraft/x/LICENSE"])

    def test_repository_has_no_violations(self):
        self.assertEqual(check_licenses.own_licence_violations(), [])
        self.assertTrue(check_licenses.ASSET_LICENCE.exists())


if __name__ == "__main__":
    unittest.main()
