"""The .env editor must not reformat what it did not change."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from dashboard.envfile import EnvError, EnvFile

SAMPLE = """# provider settings
OPENAI_API_KEY=sk-abc123def456

# leave this alone
export HERMES_HOME="/home/tenant/.hermes"
QUOTED='a value with spaces'
EMPTY=
"""


class EnvFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, ".env")
        with open(self.path, "w") as fh:
            fh.write(SAMPLE)
        os.chmod(self.path, 0o600)

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip_is_byte_identical(self):
        before = open(self.path, "rb").read()
        EnvFile(self.path).save()
        self.assertEqual(open(self.path, "rb").read(), before)

    def test_keys_are_masked(self):
        keys = {k["key"]: k for k in EnvFile(self.path).keys()}
        self.assertNotIn("abc123def456", keys["OPENAI_API_KEY"]["masked"])
        self.assertTrue(keys["OPENAI_API_KEY"]["masked"].startswith("sk"))
        self.assertEqual(keys["EMPTY"]["masked"], "")

    def test_values_read_back_unquoted(self):
        env = EnvFile(self.path)
        self.assertEqual(env.value("QUOTED"), "a value with spaces")
        self.assertEqual(env.value("HERMES_HOME"), "/home/tenant/.hermes")

    def test_set_replaces_only_that_line(self):
        env = EnvFile(self.path)
        env.set("OPENAI_API_KEY", "sk-new")
        env.save()
        text = open(self.path).read()
        self.assertIn("# provider settings", text)
        self.assertIn("OPENAI_API_KEY=sk-new", text)
        self.assertIn("QUOTED='a value with spaces'", text)  # untouched, quotes kept

    def test_set_preserves_export_prefix(self):
        """The prefix is the user's style; only the value changes. A plain path
        is written unquoted — quoting is reserved for values that need it."""
        env = EnvFile(self.path)
        env.set("HERMES_HOME", "/srv/hermes")
        self.assertIn("export HERMES_HOME=/srv/hermes", env.text())

    def test_quotes_a_value_with_spaces(self):
        env = EnvFile(self.path)
        env.set("NEW_VAR", "two words")
        self.assertIn('NEW_VAR="two words"', env.text())

    def test_invalid_key_is_refused(self):
        with self.assertRaises(EnvError):
            EnvFile(self.path).set("A B", "1")

    def test_newline_in_value_is_refused(self):
        with self.assertRaises(EnvError):
            EnvFile(self.path).set("KEY", "one\ntwo")

    def test_save_keeps_0600_and_is_atomic(self):
        env = EnvFile(self.path)
        env.set("X", "1")
        env.save()
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)
        leftovers = [f for f in os.listdir(self.tmp.name) if f.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_missing_file_starts_empty(self):
        fresh = os.path.join(self.tmp.name, "new.env")
        env = EnvFile(fresh)
        env.set("A", "1")
        env.save()
        self.assertEqual(open(fresh).read(), "A=1\n")


if __name__ == "__main__":
    unittest.main()
