"""Repo TOML must stay TOML 1.0: CI's Python (3.11-3.13 tomllib) rejects TOML 1.1
features such as multi-line inline tables, which newer local Pythons accept."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
# An inline table opened at the end of a line (`key = {` + newline) is TOML 1.1.
MULTILINE_INLINE_TABLE = re.compile(r"=\s*\{[^}\n]*$", re.M)


class TomlCompatTests(unittest.TestCase):
    def test_no_multiline_inline_tables(self):
        offenders = []
        for path in sorted(ROOT.glob("**/*.toml")):
            if any(part in (".git", "node_modules", "bin", "obj") for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8")
            for match in MULTILINE_INLINE_TABLE.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                offenders.append(f"{path.relative_to(ROOT)}:{line}")
        self.assertEqual(offenders, [], "multi-line inline tables (TOML 1.1): "
                         + ", ".join(offenders))


if __name__ == "__main__":
    unittest.main()
