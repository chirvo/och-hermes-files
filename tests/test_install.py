"""The installer: checksum-verified, idempotent, and it must not explode twice."""

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "hermes-home")
        os.makedirs(self.home)
        self.tarball = os.path.join(self.tmp.name, "hermes-files-0.1.0.tar.gz")
        with tarfile.open(self.tarball, "w:gz") as tar:
            # tar -xzf must land a directory called hermes-files
            tar.add(os.path.join(ROOT, "plugin.yaml"), arcname="hermes-files/plugin.yaml")
            tar.add(os.path.join(ROOT, "dashboard"), arcname="hermes-files/dashboard")
        self.sha = hashlib.sha256(open(self.tarball, "rb").read()).hexdigest()

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, sha=None):
        env = {**os.environ, "HERMES_HOME": self.home}
        env.pop("HERMES_FILES_RESTART_CMD", None)
        return subprocess.run(["sh", os.path.join(ROOT, "scripts", "install.sh"), self.tarball, sha or self.sha],
                              capture_output=True, text=True, env=env)

    def test_installs_and_can_run_twice(self):
        first = self.install()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.home, "plugins", "hermes-files", "plugin.yaml")))
        second = self.install()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.install()

        plugins = os.path.join(self.home, "plugins")
        olds = [n for n in os.listdir(plugins) if n.startswith("hermes-files.old.")]
        self.assertLessEqual(len(olds), 1, f"rollback copies accumulate: {olds}")

        # the banner must print a bare version, not the YAML comment beside it
        self.assertRegex(second.stdout.strip(), r"installed \d+\.\d+\.\d+ to ",
                         second.stdout)

    def test_bad_checksum_refuses(self):
        result = self.install(sha="0" * 64)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.home, "plugins", "hermes-files")))

    def test_missing_arguments_are_usage_errors(self):
        result = subprocess.run(["sh", os.path.join(ROOT, "scripts", "install.sh")], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
