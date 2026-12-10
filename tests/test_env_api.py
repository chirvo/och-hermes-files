"""The secrets endpoints: masked by default, reveals limited and audited,
writes validated, apply refuses to lie about health."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import plugin_api
from dashboard.audit import Audit
from dashboard.limits import Window


class EnvApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.env_path = os.path.join(self.base, ".env")
        with open(self.env_path, "w") as fh:
            fh.write("OPENAI_API_KEY=sk-secret-value-123\n# keep me\nOTHER=1\n")
        self.audit_path = os.path.join(self.base, "audit.jsonl")
        self._env = dict(os.environ)
        os.environ["HERMES_FILES_ENV"] = self.env_path
        os.environ["HERMES_HOME"] = self.base
        plugin_api._audit = lambda: Audit(self.audit_path)
        plugin_api.LIMITS["reveal"] = Window(limit=3, seconds=60)
        app = FastAPI()
        app.include_router(plugin_api.router, prefix="/api/plugins/hermes-files")
        self.client = TestClient(app)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self._env)
        self.tmp.cleanup()

    def audit_rows(self):
        return [json.loads(l) for l in open(self.audit_path)] if os.path.exists(self.audit_path) else []

    def test_list_is_masked(self):
        r = self.client.get("/api/plugins/hermes-files/env")
        self.assertEqual(r.status_code, 200)
        keys = {k["key"]: k for k in r.json()["keys"]}
        self.assertNotIn("secret-value", json.dumps(r.json()))
        self.assertTrue(keys["OPENAI_API_KEY"]["has_value"])

    def test_reveal_returns_value_and_audits(self):
        r = self.client.post("/api/plugins/hermes-files/env/reveal", params={"key": "OPENAI_API_KEY"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["value"], "sk-secret-value-123")
        self.assertEqual(self.audit_rows()[-1]["action"], "reveal")
        self.assertNotIn("secret-value", json.dumps(self.audit_rows()))

    def test_reveal_is_rate_limited(self):
        for _ in range(3):
            self.assertEqual(self.client.post("/api/plugins/hermes-files/env/reveal", params={"key": "OTHER"}).status_code, 200)
        self.assertEqual(self.client.post("/api/plugins/hermes-files/env/reveal", params={"key": "OTHER"}).status_code, 429)

    def test_unknown_key_is_404(self):
        self.assertEqual(self.client.post("/api/plugins/hermes-files/env/reveal", params={"key": "NOPE"}).status_code, 404)

    def test_write_preserves_the_rest_of_the_file(self):
        r = self.client.put("/api/plugins/hermes-files/env", params={"key": "OTHER"}, json={"value": "2"})
        self.assertEqual(r.status_code, 200)
        text = open(self.env_path).read()
        self.assertIn("OTHER=2", text)
        self.assertIn("# keep me", text)
        # the test creates the file 0644 on purpose: a write must tighten it
        self.assertEqual(os.stat(self.env_path).st_mode & 0o777, 0o600)

    def test_invalid_key_is_400(self):
        r = self.client.put("/api/plugins/hermes-files/env", params={"key": "BAD KEY"}, json={"value": "1"})
        self.assertEqual(r.status_code, 400)

    def test_apply_without_restart_command_is_501(self):
        os.environ.pop("HERMES_FILES_RESTART_CMD", None)
        self.assertEqual(self.client.post("/api/plugins/hermes-files/env/apply").status_code, 501)


if __name__ == "__main__":
    unittest.main()
