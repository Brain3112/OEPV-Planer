# SPDX-License-Identifier: EUPL-1.2
"""Offline distribution checks. These do not contact GitHub or run HACS."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "oepv_planer"


class Distribution(unittest.TestCase):
    def test_default_branch_layout(self):
        hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
        manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertFalse(hacs.get("content_in_root"))
        self.assertFalse(hacs.get("zip_release"))
        self.assertEqual(
            list(COMPONENT.parent.glob("*/manifest.json")),
            [COMPONENT / "manifest.json"],
        )
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertTrue(manifest["codeowners"])
        self.assertTrue(
            {"frontend", "http", "websocket_api"} <= set(manifest["dependencies"])
        )
        self.assertEqual(
            manifest["issue_tracker"], manifest["documentation"] + "#support"
        )
        for lang in ("README.md", "README.de.md"):
            text = (ROOT / lang).read_text(encoding="utf-8")
            self.assertIn("## Support", text.splitlines())
            self.assertIn("**Version " + manifest["version"] + "**", text)

    def test_standalone_component(self):
        # A HACS integration download only needs the component subtree.
        self.assertTrue((COMPONENT / "www/oepv-planer-card.js").is_file())
        self.assertFalse((ROOT / "www/oepv-planer-card.js").exists())
        self.assertEqual(
            (ROOT / "LICENSE").read_bytes(), (COMPONENT / "LICENSE").read_bytes()
        )
        for lang in ("de", "en"):
            self.assertTrue((COMPONENT / "translations" / f"{lang}.json").is_file())
