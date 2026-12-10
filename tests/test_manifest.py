"""The dashboard contract: without a manifest and an entry module, the tab and the
API never mount — the plugin is installed and silently does nothing."""

import json
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DASH = os.path.join(ROOT, "dashboard")


class ManifestTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(DASH, "manifest.json"), encoding="utf-8") as fh:
            self.manifest = json.load(fh)

    def test_required_keys(self):
        for key in ("name", "label", "version", "tab", "entry", "api"):
            self.assertIn(key, self.manifest)

    def test_name_matches_plugin_yaml(self):
        yaml = open(os.path.join(ROOT, "plugin.yaml"), encoding="utf-8").read()
        self.assertIn(f"name: {self.manifest['name']}", yaml)

    def test_tab_has_a_path(self):
        self.assertTrue(self.manifest["tab"]["path"].startswith("/"))

    def test_api_and_entry_files_exist(self):
        self.assertTrue(os.path.isfile(os.path.join(DASH, self.manifest["api"])))
        self.assertTrue(os.path.isfile(os.path.join(DASH, self.manifest["entry"])))

    def test_entry_points_at_the_plugin_page(self):
        js = open(os.path.join(DASH, self.manifest["entry"]), encoding="utf-8").read()
        self.assertIn("/api/plugins/hermes-files/ui/", js)


if __name__ == "__main__":
    unittest.main()
