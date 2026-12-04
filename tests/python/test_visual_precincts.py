"""Exercise the actual runtime precinct index and the absent-data no-op."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class VisualPrecinctTests(unittest.TestCase):
    def test_runtime_precinct_and_absent_byte_identity(self):
        dotnet = shutil.which("dotnet")
        if not dotnet:
            self.skipTest("file-based C# test requires .NET 10 SDK")
        sdks = subprocess.check_output([dotnet, "--list-sdks"], text=True).splitlines()
        if not any(int(sdk.split(".", 1)[0]) >= 10 for sdk in sdks):
            self.skipTest("file-based C# test requires .NET 10 SDK")
        implementation = ROOT / "game/scripts/World/LandmarkPrecincts.cs"
        checks = ROOT / "tests/data/structures/check_visual_precincts.cs"
        with tempfile.TemporaryDirectory() as work:
            program = Path(work) / "CheckVisualPrecincts.cs"
            program.write_text(implementation.read_text() + "\n" + checks.read_text())
            subprocess.run([dotnet, "run", "--file", str(program)], check=True)
