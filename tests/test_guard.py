"""Path confinement. Stdlib unittest on purpose: this ships to customer boxes
where pip may not exist, and a plugin that cannot test itself there is a plugin
nobody can trust.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from dashboard.guard import Guard, from_env


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        self.root = os.path.join(self.base, "files")
        os.makedirs(os.path.join(self.root, "notes"))
        with open(os.path.join(self.root, "notes", "a.md"), "w") as fh:
            fh.write("hello")

    def tearDown(self):
        self.tmp.cleanup()

    # --- allowed -------------------------------------------------------
    def test_accepts_a_path_inside_the_root(self):
        target = os.path.join(self.root, "notes", "a.md")
        self.assertEqual(Guard([self.root]).resolve(target), target)

    def test_symlink_inside_the_root_is_allowed(self):
        target = os.path.join(self.root, "notes", "a.md")
        link = os.path.join(self.root, "alias.md")
        os.symlink(target, link)
        self.assertEqual(Guard([self.root]).resolve(link), target)

    def test_relative_is_the_display_path(self):
        g = Guard([self.root])
        self.assertEqual(g.relative(self.root), ".")
        self.assertEqual(g.relative(os.path.join(self.root, "notes", "a.md")), os.path.join("notes", "a.md"))

    # --- refused -------------------------------------------------------
    def test_rejects_etc_passwd(self):
        with self.assertRaises(PermissionError):
            Guard([self.root]).resolve("/etc/passwd")

    def test_rejects_dotdot_escape(self):
        with self.assertRaises(PermissionError):
            Guard([self.root]).resolve(os.path.join(self.root, "notes", "..", "..", "etc"))

    def test_rejects_symlink_that_escapes(self):
        secret = os.path.join(self.base, "secret.txt")
        with open(secret, "w") as fh:
            fh.write("nope")
        link = os.path.join(self.root, "notes", "escape")
        os.symlink(secret, link)
        with self.assertRaises(PermissionError):
            Guard([self.root]).resolve(link)

    def test_rejects_junk_and_relative(self):
        g = Guard([self.root])
        for bad in ("", "   ", None, "relative/path", "~/../../etc"):
            with self.subTest(bad=bad), self.assertRaises(PermissionError):
                g.resolve(bad)

    def test_refuses_over_broad_roots(self):
        for bad in ("/", os.path.expanduser("~")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Guard([bad])
        with self.assertRaises(ValueError):
            Guard([])

    def test_from_env_defaults_to_home_files(self):
        """Default root is ~/files, not the home directory itself: the guard
        refuses an over-broad root, and $HOME is as over-broad as it gets."""
        saved = os.environ.pop("HERMES_FILES_ROOTS", None)
        try:
            self.assertEqual(from_env({}).roots, (os.path.join(os.path.realpath(os.path.expanduser("~")), "files"),))
        finally:
            if saved is not None:
                os.environ["HERMES_FILES_ROOTS"] = saved

    def test_from_env_reads_a_pathsep_list(self):
        a = os.path.join(self.base, "a"); b = os.path.join(self.base, "b")
        os.makedirs(a); os.makedirs(b)
        self.assertEqual(from_env({"HERMES_FILES_ROOTS": f"{a}{os.pathsep}{b}"}).roots, (a, b))


if __name__ == "__main__":
    unittest.main()
