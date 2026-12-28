"""Consistencia de la versión CalVer (año corregido) entre código y metadatos."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.__version__ import __version__, __version_info__  # noqa: E402

EXPECTED_VERSION = "2026.12.2"


class VersionMetadataTests(unittest.TestCase):
    def test_version_en_codigo(self):
        self.assertEqual(__version__, EXPECTED_VERSION)
        self.assertEqual(__version_info__, (2026, 12, 2))
        self.assertEqual(".".join(str(part) for part in __version_info__), __version__)

    def test_version_en_pyproject(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'^version\s*=\s*"([^"]+)"', text, flags=re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), EXPECTED_VERSION)

    def test_changelog_publica_primero_la_version_corregida(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        releases = re.findall(r"^## \[v([^\]]+)\] - (\d{4}-\d{2}-\d{2})$", text, flags=re.MULTILINE)
        self.assertTrue(releases)
        self.assertEqual(releases[0], (EXPECTED_VERSION, "2026-12-28"))
        # Las etiquetas antiguas se documentan como error de año, no como año vigente.
        self.assertIn("v2024.12.0", text)
        self.assertIn("v2024.12.1", text)
        self.assertIn("año correcto es **2026**", text)

    def test_readme_muestra_version_actual(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"**Versión actual:** `v{EXPECTED_VERSION}`", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
