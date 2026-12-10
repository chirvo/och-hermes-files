"""The page is part of the product: it must be served, and it must not be able to
reach outside the plugin's own API."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import plugin_api


class UiTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(plugin_api.router, prefix="/api/plugins/hermes-files")
        self.client = TestClient(app)

    def test_ui_redirects_to_the_page(self):
        r = self.client.get("/api/plugins/hermes-files/ui", follow_redirects=False)
        self.assertEqual(r.status_code, 307)
        self.assertTrue(r.headers["location"].endswith("ui/index.html"))

    def test_page_and_script_are_served(self):
        page = self.client.get("/api/plugins/hermes-files/ui/index.html")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Files &amp; secrets", page.text)
        script = self.client.get("/api/plugins/hermes-files/ui/app.js")
        self.assertEqual(script.status_code, 200)
        self.assertIn("plugins/hermes-files", script.text)

    def test_page_has_no_third_party_requests(self):
        script = self.client.get("/api/plugins/hermes-files/ui/app.js").text
        page = self.client.get("/api/plugins/hermes-files/ui/index.html").text
        for blob in (script, page):
            self.assertNotIn("http://", blob)
            self.assertNotIn("https://", blob)
            self.assertNotIn("cdn.", blob)


if __name__ == "__main__":
    unittest.main()
