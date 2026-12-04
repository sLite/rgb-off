import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "rgb-off"
LOADER = importlib.machinery.SourceFileLoader("rgb_off", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
rgb_off = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(rgb_off)


def inventory(*devices):
    lines = [f"{index}: {device}\n  Modes: Direct Static" for index, device in enumerate(devices)]
    return subprocess.CompletedProcess([], 0, stdout="\n".join(lines), stderr="")


APPLIED = subprocess.CompletedProcess([], 0, stdout="", stderr="")


class RGBOffTests(unittest.TestCase):
    def setUp(self):
        self.command = self.enterContext(patch.object(rgb_off.subprocess, "run"))
        self.sleep = self.enterContext(patch.object(rgb_off.time, "sleep"))
        self.logs = self.enterContext(self.assertLogs("rgb-off", level="INFO"))

    def test_ready_devices_are_applied_individually_with_explicit_configuration(self):
        self.command.side_effect = [inventory(*reversed(rgb_off.EXPECTED_DEVICES)), *[APPLIED] * 3]

        self.assertTrue(rgb_off.turn_off_lighting())

        self.assertEqual(self.command.call_count, 4)
        applications = self.command.call_args_list[1:]
        for device, invocation in zip(rgb_off.EXPECTED_DEVICES, applications):
            application = invocation.args[0]
            self.assertEqual(application[:4],
                             [rgb_off.OPENRGB, "--noautoconnect", "--config", str(rgb_off.CONFIGURATION)])
            self.assertEqual(application[-6:],
                             ["--device", device, "--mode", "static", "--color", "000000"])
            self.assertNotIn("--size", application)
        self.sleep.assert_not_called()

    def test_late_gpu_is_logged_and_retried_before_application(self):
        gpu, keyboard, motherboard = rgb_off.EXPECTED_DEVICES
        self.command.side_effect = [
            inventory(keyboard, motherboard),
            inventory(gpu, keyboard, motherboard),
            *[APPLIED] * 3,
        ]

        self.assertTrue(rgb_off.turn_off_lighting())

        self.assertEqual(self.command.call_count, 5)
        self.sleep.assert_called_once_with(rgb_off.RETRY_DELAY_SECONDS)
        self.assertTrue(any(f"devices not ready: {gpu}" in line for line in self.logs.output))

    def test_persistently_missing_device_is_skipped_after_final_attempt(self):
        gpu, keyboard, motherboard = rgb_off.EXPECTED_DEVICES
        self.command.side_effect = [
            *[inventory(gpu, motherboard)] * rgb_off.MAX_ATTEMPTS,
            *[APPLIED] * 2,
        ]

        self.assertTrue(rgb_off.turn_off_lighting())

        self.assertEqual(self.command.call_count, rgb_off.MAX_ATTEMPTS + 2)
        self.assertEqual(self.sleep.call_count, rgb_off.MAX_ATTEMPTS - 1)
        detections = self.command.call_args_list[:rgb_off.MAX_ATTEMPTS]
        self.assertTrue(all(call.args[0][-1] == "--list-devices" for call in detections))
        applied = [call.args[0][-5] for call in self.command.call_args_list[rgb_off.MAX_ATTEMPTS:]]
        self.assertEqual(applied, [gpu, motherboard])
        self.assertTrue(any(f"devices not ready: {keyboard}" in line for line in self.logs.output))
        self.assertTrue(any("detected devices only" in line for line in self.logs.output))

    def test_partial_application_failure_on_final_attempt_fails(self):
        gpu, _, motherboard = rgb_off.EXPECTED_DEVICES
        self.command.side_effect = [
            *[inventory(gpu, motherboard)] * rgb_off.MAX_ATTEMPTS,
            subprocess.CalledProcessError(1, [rgb_off.OPENRGB], stderr="controller write failed"),
        ]

        self.assertFalse(rgb_off.turn_off_lighting())

        self.assertEqual(self.sleep.call_count, rgb_off.MAX_ATTEMPTS - 1)
        self.assertTrue(any("ERROR" in line for line in self.logs.output))

    def test_no_detected_devices_fail_without_application(self):
        self.command.return_value = inventory()

        self.assertFalse(rgb_off.turn_off_lighting())

        self.assertEqual(self.command.call_count, rgb_off.MAX_ATTEMPTS)
        self.assertTrue(any("no expected devices detected" in line for line in self.logs.output))

    def test_device_names_in_diagnostics_do_not_count_as_detected(self):
        output = "Warning: devices pending: " + ", ".join(rgb_off.EXPECTED_DEVICES)
        self.command.return_value = subprocess.CompletedProcess([], 0, output, "")

        self.assertFalse(rgb_off.turn_off_lighting())
        self.assertEqual(self.command.call_count, rgb_off.MAX_ATTEMPTS)

    def test_failed_detection_is_retried(self):
        self.command.side_effect = [
            subprocess.CalledProcessError(1, [rgb_off.OPENRGB]),
            inventory(*rgb_off.EXPECTED_DEVICES),
            *[APPLIED] * 3,
        ]

        self.assertTrue(rgb_off.turn_off_lighting())
        self.sleep.assert_called_once_with(rgb_off.RETRY_DELAY_SECONDS)

    def test_device_disappearing_during_application_is_retried(self):
        self.command.side_effect = [
            inventory(*rgb_off.EXPECTED_DEVICES),
            subprocess.CalledProcessError(255, [rgb_off.OPENRGB, "--device"]),
            inventory(*reversed(rgb_off.EXPECTED_DEVICES)),
            *[APPLIED] * 3,
        ]

        self.assertTrue(rgb_off.turn_off_lighting())
        self.assertEqual(self.command.call_count, 6)
        self.sleep.assert_called_once_with(rgb_off.RETRY_DELAY_SECONDS)

    def test_hung_detection_is_bounded_and_fails(self):
        self.command.side_effect = subprocess.TimeoutExpired([rgb_off.OPENRGB], 12)

        self.assertFalse(rgb_off.turn_off_lighting())

        self.assertEqual(self.command.call_count, rgb_off.MAX_ATTEMPTS)
        for call in self.command.call_args_list:
            self.assertEqual(call.kwargs["timeout"], rgb_off.COMMAND_TIMEOUT_SECONDS)
        self.assertEqual(self.sleep.call_count, rgb_off.MAX_ATTEMPTS - 1)

    def test_missing_executable_fails_immediately(self):
        self.command.side_effect = FileNotFoundError(rgb_off.OPENRGB)

        self.assertFalse(rgb_off.turn_off_lighting())

        self.command.assert_called_once()
        self.sleep.assert_not_called()

    def test_zero_exit_with_cli_error_is_retried_and_reported(self):
        failure = subprocess.CompletedProcess([], 0, stdout="Wrong number of colors specified for mode Static", stderr="")
        self.command.side_effect = [inventory(*rgb_off.EXPECTED_DEVICES), failure] * rgb_off.MAX_ATTEMPTS
        self.assertFalse(rgb_off.turn_off_lighting())
        self.assertEqual(self.sleep.call_count, rgb_off.MAX_ATTEMPTS - 1)
        self.assertTrue(any("Wrong number of colors" in line for line in self.logs.output))

    def test_later_device_failure_retries_full_application(self):
        self.command.side_effect = [
            inventory(*rgb_off.EXPECTED_DEVICES), APPLIED, APPLIED,
            subprocess.CalledProcessError(1, [rgb_off.OPENRGB], stderr="controller write failed"),
            inventory(*reversed(rgb_off.EXPECTED_DEVICES)), *[APPLIED] * 3,
        ]
        self.assertTrue(rgb_off.turn_off_lighting())
        self.sleep.assert_called_once_with(rgb_off.RETRY_DELAY_SECONDS)
        self.assertTrue(any("controller write failed" in line for line in self.logs.output))


class PrepareConfigurationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = root / "etc"
        self.target = root / "run" / "rgb-off" / "openrgb"
        self.source.mkdir()
        (self.source / "OpenRGB.json").write_text("packaged")
        self.enterContext(patch.object(rgb_off, "CONFIGURATION_SOURCE", self.source))
        self.enterContext(patch.object(rgb_off, "CONFIGURATION", self.target))

    def test_packaged_settings_replace_settings_rewritten_by_openrgb(self):
        self.target.mkdir(parents=True)
        (self.target / "OpenRGB.json").write_text("rewritten")

        rgb_off.prepare_configuration()

        self.assertEqual((self.target / "OpenRGB.json").read_text(), "packaged")

    def test_runtime_directory_is_created_private(self):
        rgb_off.prepare_configuration()

        self.assertEqual(self.target.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.target / "OpenRGB.json").read_text(), "packaged")

    def test_missing_settings_fail_without_running_openrgb(self):
        (self.source / "OpenRGB.json").unlink()
        self.source.rmdir()
        with patch.object(rgb_off, "turn_off_lighting") as turn_off, \
             patch.object(rgb_off.logging, "basicConfig"), \
             self.assertLogs("rgb-off", level="ERROR"):
            self.assertEqual(rgb_off.main(), 1)
        turn_off.assert_not_called()


if __name__ == "__main__":
    unittest.main()
