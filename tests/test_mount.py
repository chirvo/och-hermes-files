"""The dashboard loads plugin_api.py by path, as a standalone module.

That is a different world from `import dashboard.plugin_api`: relative imports
fail, the loader logs a warning and moves on, and the plugin is installed,
discovered, visible — and inert. This test does exactly what the loader does.
"""

import importlib.util
import os
import sys
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
API = os.path.join(ROOT, "dashboard", "plugin_api.py")


def load_standalone():
    """Same shape as hermes_cli.plugin_isolation.import_user_code()."""
    sys.modules.pop("hermes_dashboard_plugin_hermes_files", None)
    spec = importlib.util.spec_from_file_location("hermes_dashboard_plugin_hermes_files", API)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class MountTests(unittest.TestCase):
    def test_module_loads_the_way_the_dashboard_loads_it(self):
        module = load_standalone()
        self.assertTrue(hasattr(module, "router"), "the loader requires a module-level `router`")
        self.assertGreater(len(module.router.routes), 5)

    def test_routes_include_the_ui_and_the_api(self):
        paths = [getattr(r, "path", "") for r in load_standalone().router.routes]
        for expected in ("/list", "/read", "/upload", "/env", "/env/reveal", "/ui/index.html"):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
