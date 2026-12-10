"""(a) every endpoint is limited, (b) the plugin never fetches or updates itself."""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)

from dashboard import plugin_api
from dashboard.limits import Window


class LimitTests(unittest.TestCase):
    def test_every_route_calls_the_limiter(self):
        src = open(os.path.join(ROOT, "dashboard", "plugin_api.py")).read()
        routes = re.findall(r'@router\.(?:get|post|put|delete)\("([^"]+)"\)\s*\ndef ([a-z_]+)\(', src)
        self.assertTrue(routes)
        for path, fn in routes:
            body = src.split(f"def {fn}(", 1)[1].split("\n@router", 1)[0]
            self.assertIn("_limit(", body, f"{path} has no rate limit")

    def test_window_blocks_then_forgets(self):
        now = [0.0]
        w = Window(limit=2, seconds=10, clock=lambda: now[0])
        self.assertTrue(w.allow("k"))
        self.assertTrue(w.allow("k"))
        self.assertFalse(w.allow("k"))
        now[0] = 11
        self.assertTrue(w.allow("k"))

    def test_no_self_update(self):
        bad = re.compile(r"(git\s+clone|pip\s+install|subprocess\.run\(\s*\"curl|urllib\.request\.urlopen\(\s*http|requests\.get\(\s*http)", re.I)
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "dashboard")):
            for name in files:
                if not name.endswith(".py"):
                    continue
                text = open(os.path.join(dirpath, name)).read()
                self.assertIsNone(bad.search(text), f"{name} appears to fetch or install code")

    def test_version_is_pinned_in_the_manifest(self):
        manifest = open(os.path.join(ROOT, "plugin.yaml")).read()
        self.assertRegex(manifest, r'version:\s*"\d+\.\d+\.\d+"')


if __name__ == "__main__":
    unittest.main()
