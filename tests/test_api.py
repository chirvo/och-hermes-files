"""API surface: traversal refused, size caps, writes audited."""

import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import plugin_api

MAX = plugin_api.MAX_UPLOAD_BYTES


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.root = os.path.join(self.base, "files")
        os.makedirs(os.path.join(self.root, "sub"))
        self.audit_path = os.path.join(self.base, "audit.jsonl")
        with open(os.path.join(self.root, "note.md"), "w") as fh:
            fh.write("# hello")
        self._env = dict(os.environ)
        os.environ["HERMES_FILES_ROOTS"] = self.root
        os.environ["HERMES_HOME"] = self.base
        from dashboard.audit import Audit
        plugin_api._audit = lambda: Audit(self.audit_path)
        app = FastAPI()
        app.include_router(plugin_api.router, prefix="/api/plugins/hermes-files")
        self.client = TestClient(app)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self._env)
        self.tmp.cleanup()

    def audit_rows(self):
        if not os.path.exists(self.audit_path):
            return []
        return [json.loads(l) for l in open(self.audit_path) if l.strip()]

    # --- read path -----------------------------------------------------
    def test_lists_a_directory(self):
        r = self.client.get("/api/plugins/hermes-files/list", params={"path": self.root})
        self.assertEqual(r.status_code, 200)
        names = [e["name"] for e in r.json()["entries"]]
        self.assertIn("note.md", names)
        self.assertEqual(names[0], "sub", "directories sort before files")

    def test_reads_a_text_file(self):
        r = self.client.get("/api/plugins/hermes-files/read", params={"path": os.path.join(self.root, "note.md")})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["text"], "# hello")

    def test_traversal_is_403(self):
        r = self.client.get("/api/plugins/hermes-files/list", params={"path": "/etc"})
        self.assertEqual(r.status_code, 403)

    def test_symlink_escape_is_403(self):
        secret = os.path.join(self.base, "secret")
        open(secret, "w").write("x")
        link = os.path.join(self.root, "sneaky")
        os.symlink(secret, link)
        r = self.client.get("/api/plugins/hermes-files/read", params={"path": link})
        self.assertEqual(r.status_code, 403)

    def test_oversized_read_is_413(self):
        big = os.path.join(self.root, "big.txt")
        with open(big, "w") as fh:
            fh.write("x" * (plugin_api.MAX_READ_BYTES + 10))
        r = self.client.get("/api/plugins/hermes-files/read", params={"path": big})
        self.assertEqual(r.status_code, 413)

    # --- write path ----------------------------------------------------
    def _upload(self, name, data):
        return self.client.post(
            "/api/plugins/hermes-files/upload",
            params={"path": os.path.join(self.root, "sub")},
            files={"file": (name, io.BytesIO(data), "application/octet-stream")},
        )

    def test_upload_writes_and_audits(self):
        r = self._upload("new.txt", b"payload")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(os.path.exists(os.path.join(self.root, "sub", "new.txt")))
        rows = self.audit_rows()
        self.assertEqual(rows[-1]["action"], "upload")
        self.assertEqual(rows[-1]["bytes"], 7)

    def test_upload_over_limit_is_413(self):
        r = self._upload("big.bin", b"x" * (MAX + 1))
        self.assertEqual(r.status_code, 413)
        self.assertFalse(os.path.exists(os.path.join(self.root, "sub", "big.bin")))

    def test_mkdir_and_rename_are_audited(self):
        r = self.client.post("/api/plugins/hermes-files/mkdir", params={"path": os.path.join(self.root, "fresh")})
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/api/plugins/hermes-files/rename",
                             params={"path": os.path.join(self.root, "fresh"), "to": os.path.join(self.root, "renamed")})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([row["action"] for row in self.audit_rows()], ["mkdir", "rename"])

    def test_mkdir_outside_is_403(self):
        r = self.client.post("/api/plugins/hermes-files/mkdir", params={"path": "/tmp/nope-outside"})
        self.assertEqual(r.status_code, 403)


if __name__ == "__main__":
    unittest.main()
