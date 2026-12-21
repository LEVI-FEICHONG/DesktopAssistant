"""Host-only tests for the build verifier, not an ESP32-P4 compilation."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from verify_build import PROFILES, REQUIRED, assert_config, compile_profile, settings, write_defaults


class VerifyBuildTests(unittest.TestCase):
    def test_defaults_are_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ROOT / "sdkconfig.defaults"
            original = source.read_bytes()
            defaults = Path(tmp) / "defaults"
            write_defaults(source, defaults, PROFILES["landscape"])
            self.assertEqual(source.read_bytes(), original)
            result = settings(defaults)
            self.assertEqual(result["CONFIG_DESK_ENABLE_DSI"], "y")
            self.assertEqual(result["CONFIG_DESK_TOUCH_CHECK"], "y")
            self.assertEqual(result["CONFIG_DESK_ROTATE_270"], "n")
            self.assertEqual(defaults.read_text().count("CONFIG_DESK_ENABLE_DSI="), 1)

    def test_config_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "sdkconfig"
            for profile, overrides in PROFILES.items():
                entries = dict(REQUIRED, **overrides)
                config.write_text("\n".join(
                    f"# {k} is not set" if v == "n" else f"{k}={v}"
                    for k, v in entries.items()
                ), encoding="utf-8")
                self.assertEqual(assert_config(config, profile), entries)
            with self.assertRaisesRegex(RuntimeError, "CONFIG_DESK_ENABLE_DSI"):
                assert_config(config, "diagnostic")
            config.write_text("", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "CONFIG_IDF_TARGET"):
                assert_config(config, "landscape")

    def test_failed_config_never_reaches_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)

            def fake_command(command, root, log, env):
                self.assertEqual(command[-1], "reconfigure")
                (directory / "landscape/sdkconfig").write_text("", encoding="utf-8")

            with patch("verify_build.run_logged", side_effect=fake_command) as call:
                result = compile_profile(ROOT, directory, "landscape", ["mock"], {})
                self.assertEqual(result["status"], "failed")
                self.assertEqual(call.call_count, 1)

    def test_missing_artifact_is_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)

            def fake_command(command, root, log, env):
                if command[-1] == "reconfigure":
                    config = directory / "landscape/sdkconfig"
                    config.write_text("\n".join(f"{k}={v}" for k, v in
                                               dict(REQUIRED, **PROFILES["landscape"]).items()))

            with patch("verify_build.run_logged", side_effect=fake_command) as call:
                result = compile_profile(ROOT, directory, "landscape", ["mock"], {})
                self.assertEqual(call.call_count, 2)
                self.assertEqual(result["status"], "failed")
                self.assertIn("missing", result["error"])


if __name__ == "__main__":
    unittest.main()
