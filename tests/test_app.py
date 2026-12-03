"""Tests for the main backend features of ios-remote (app.py and config)."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import unittest
from unittest.mock import MagicMock, patch

from tests.support import BaseAppTestCase, REPO_ROOT, app_module


class TestDeviceConnection(BaseAppTestCase):
    """Tests for WebDriverAgent bundle discovery and USB client connection."""

    def test_get_bundle_id_returns_wda_identifier(self):
        self.mock_device.installation.iter_installed.return_value = [
            {
                "CFBundleIdentifier": "com.apple.system.without_display_name",
            },
            {
                "CFBundleDisplayName": "Safari",
                "CFBundleIdentifier": "com.apple.mobilesafari",
            },
            {
                "CFBundleDisplayName": "WebDriverAgentRunner-Runner",
                "CFBundleIdentifier": "com.facebook.wda.WebDriverAgent.Runner",
            },
        ]

        bundle_id = app_module._get_bundle_id()

        self.assertEqual(bundle_id, "com.facebook.wda.WebDriverAgent.Runner")

    def test_get_bundle_id_raises_when_missing(self):
        self.mock_device.installation.iter_installed.return_value = [
            {
                "CFBundleDisplayName": "Settings",
                "CFBundleIdentifier": "com.apple.Preferences",
            }
        ]

        with self.assertRaisesRegex(Exception, "No Bundle!!!!"):
            app_module._get_bundle_id()

    def test_get_bundle_id_raises_when_no_apps_installed(self):
        self.mock_device.installation.iter_installed.return_value = []

        with self.assertRaisesRegex(Exception, "No Bundle!!!!"):
            app_module._get_bundle_id()

    def test_connect_device_creates_usb_client_with_discovered_bundle(self):
        self.mock_device.installation.iter_installed.return_value = [
            {
                "CFBundleDisplayName": "WebDriverAgentRunner-Runner",
                "CFBundleIdentifier": "com.example.wda.Runner",
            }
        ]
        expected_client = MagicMock()
        with patch.object(
            app_module.wda, "USBClient", return_value=expected_client
        ) as usb_client_cls:
            client = app_module.connect_device()

        self.assertIs(client, expected_client)
        usb_client_cls.assert_called_once_with(wda_bundle_id="com.example.wda.Runner")

    def test_connect_device_propagates_missing_bundle_error(self):
        self.mock_device.installation.iter_installed.return_value = []

        with patch.object(app_module.wda, "USBClient") as usb_client_cls:
            with self.assertRaisesRegex(Exception, "No Bundle!!!!"):
                app_module.connect_device()

        usb_client_cls.assert_not_called()

    def test_lazy_device_and_client_initialization_for_wsgi_usage(self):
        app_module.device = None
        app_module.client = None
        lazy_device = MagicMock()
        lazy_device.installation.iter_installed.return_value = [
            {
                "CFBundleDisplayName": "WebDriverAgentRunner-Runner",
                "CFBundleIdentifier": "com.example.wda.Runner",
            }
        ]
        lazy_client = MagicMock()

        with patch.object(
            app_module.tidevice, "Device", return_value=lazy_device
        ) as device_cls, patch.object(
            app_module.wda, "USBClient", return_value=lazy_client
        ) as client_cls:
            resolved_client = app_module._get_client()

        self.assertIs(resolved_client, lazy_client)
        self.assertIs(app_module._get_device(), lazy_device)
        device_cls.assert_called_once_with()
        client_cls.assert_called_once_with(wda_bundle_id="com.example.wda.Runner")


class TestWebUIAndConfig(BaseAppTestCase):
    """Tests for index page rendering and repository configuration files."""

    def test_index_renders_remote_control_page(self):
        response = self.web_client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for expected_fragment in (
            "<title>iOS Remote</title>",
            'id="remote"',
            'id="connect-input"',
            'id="connect-stream"',
            'id="main-send"',
            'id="size-range"',
            'for="main-send"',
            'for="size-range"',
            "lock",
            "home",
            "rotation",
            "screenshot",
            "reboot",
        ):
            self.assertIn(expected_fragment, html)

    def test_device_json_is_valid_with_expected_fields(self):
        device_json_path = os.path.join(REPO_ROOT, "device.json")
        with open(device_json_path, "r", encoding="utf-8") as fh:
            config = json.load(fh)

        self.assertIn("udid", config)
        self.assertIn("wda_bundle_id", config)

    def test_root_requirements_txt_includes_runtime_dependencies(self):
        req_path = os.path.join(REPO_ROOT, "requirements.txt")
        with open(req_path, "r", encoding="utf-8") as fh:
            content = fh.read()

        for pkg in ("facebook-wda", "Flask", "Flask-Cors", "logzero", "Pillow", "tidevice"):
            self.assertIn(pkg, content)


class TestRemoteStream(BaseAppTestCase):
    """Tests for screen stream port forwarding (/remote)."""

    def test_remote_starts_tidevice_relay_without_shell_for_requested_port(self):
        mock_proc = MagicMock()
        with patch.object(
            app_module.subprocess, "Popen", return_value=mock_proc
        ) as popen_mock:
            response = self.web_client.post(
                "/remote", data={"data": json.dumps({"text": "8200"})}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "remote screen")
        popen_mock.assert_called_once_with(
            ["tidevice", "relay", "8200", "9100"],
            stdout=subprocess.DEVNULL,
        )
        mock_proc.communicate.assert_not_called()

    def test_remote_supports_custom_port(self):
        mock_proc = MagicMock()
        with patch.object(
            app_module.subprocess, "Popen", return_value=mock_proc
        ) as popen_mock:
            response = self.web_client.post(
                "/remote", data={"data": json.dumps({"text": " 9250 "})}
            )

        self.assertEqual(response.status_code, 200)
        popen_mock.assert_called_once_with(
            ["tidevice", "relay", "9250", "9100"],
            stdout=subprocess.DEVNULL,
        )

    def test_remote_rejects_invalid_or_unsafe_ports(self):
        for bad_port in ("8200; rm -rf /", "not-a-port", "0", "65536", "", True):
            with patch.object(app_module.subprocess, "Popen") as popen_mock:
                response = self.web_client.post(
                    "/remote", data={"data": json.dumps({"text": bad_port})}
                )

            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_data(as_text=True), "invalid port")
            popen_mock.assert_not_called()


class TestTouchControl(BaseAppTestCase):
    """Tests for click and drag/swipe gestures."""

    def test_click_forwards_float_coordinates_to_wda_client(self):
        response = self.web_client.post(
            "/click", data={"data": json.dumps({"disX": "0.42", "disY": "0.75"})}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "click it")
        self.mock_client.click.assert_called_once_with(0.42, 0.75)

    def test_drag_forwards_float_swipe_coordinates_to_wda_client(self):
        payload = {"disX": "0.10", "disY": "0.80", "toX": "0.10", "toY": "0.20"}
        response = self.web_client.post("/drag", data={"data": json.dumps(payload)})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "click and drag it")
        self.mock_client.swipe.assert_called_once_with(
            x1=0.10, y1=0.80, x2=0.10, y2=0.20, duration=0
        )


class TestDeviceOperations(BaseAppTestCase):
    """Tests for hardware buttons, rotation, screenshot, and reboot."""

    def test_home_launches_springboard_and_sets_portrait(self):
        self.mock_client.orientation = "LANDSCAPE"

        response = self.web_client.post("/home")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "click home button")
        self.mock_device.instruments.app_launch.assert_called_once_with(
            "com.apple.springboard"
        )
        self.assertEqual(self.mock_client.orientation, "PORTRAIT")

    def test_lock_calls_client_lock(self):
        response = self.web_client.post("/lock")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "press lock button")
        self.mock_client.lock.assert_called_once_with()

    def test_rotation_toggles_portrait_and_landscape(self):
        self.mock_client.orientation = "PORTRAIT"
        resp1 = self.web_client.post("/rotation")

        self.assertEqual(resp1.status_code, 200)
        self.assertEqual(resp1.get_data(as_text=True), "switch orientation")
        self.assertEqual(self.mock_client.orientation, "LANDSCAPE")

        resp2 = self.web_client.post("/rotation")
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(self.mock_client.orientation, "PORTRAIT")

    def test_screenshot_creates_dir_converts_to_rgb_and_saves_png(self):
        shutil.rmtree(os.path.join(self._temp_dir.name, "screenshot"))
        fixed_time = time.struct_time((2026, 12, 3, 16, 40, 5, 3, 337, 0))
        expected_file = os.path.join(
            self._temp_dir.name, "screenshot", "2026-12-03-16-40-05.png"
        )

        rgb_image = MagicMock()
        rgb_image.save.side_effect = lambda target: Path(target).write_bytes(b"PNGDATA")
        raw_image = MagicMock()
        raw_image.convert.return_value = rgb_image
        self.mock_device.screenshot.return_value = raw_image

        with patch.object(app_module.time, "localtime", return_value=fixed_time):
            response = self.web_client.post("/screenshot")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "press screenshot button")
        self.mock_device.screenshot.assert_called_once_with()
        raw_image.convert.assert_called_once_with("RGB")
        rgb_image.save.assert_called_once_with(expected_file)
        self.assertTrue(os.path.isfile(expected_file))

    def test_reboot_calls_device_reboot(self):
        response = self.web_client.post("/reboot")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "press reboot button")
        self.mock_device.reboot.assert_called_once_with()


class TestKeyboardInput(BaseAppTestCase):
    """Tests for sending text, backspace, and enter keys."""

    def test_send_forwards_text_content_to_client(self):
        for text in ("hello world", "line1\nline2", ""):
            self.mock_client.send_keys.reset_mock()
            response = self.web_client.post(
                "/send", data={"data": json.dumps({"text": text})}
            )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_data(as_text=True), "send text")
            self.mock_client.send_keys.assert_called_once_with(text)

    def test_backspace_sends_backspace_escape(self):
        response = self.web_client.post("/backspace")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "click backspace")
        self.mock_client.send_keys.assert_called_once_with("\b")

    def test_enter_sends_newline(self):
        response = self.web_client.post("/enter")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "click enter")
        self.mock_client.send_keys.assert_called_once_with("\n")


class TestRouteValidation(BaseAppTestCase):
    """Tests for HTTP method enforcement and invalid request payloads."""

    def test_post_only_endpoints_reject_get_requests(self):
        post_routes = (
            "/remote",
            "/click",
            "/drag",
            "/home",
            "/backspace",
            "/enter",
            "/lock",
            "/screenshot",
            "/rotation",
            "/reboot",
            "/send",
        )
        for route in post_routes:
            response = self.web_client.get(route)
            self.assertEqual(response.status_code, 405, f"Expected 405 for GET {route}")

    def test_unknown_route_returns_404(self):
        response = self.web_client.get("/does-not-exist")
        self.assertEqual(response.status_code, 404)

    def test_json_endpoints_fail_on_missing_or_invalid_data(self):
        for route in ("/click", "/drag", "/remote", "/send"):
            with self.assertRaises(TypeError):
                self.web_client.post(route, data={})
            with self.assertRaises(json.JSONDecodeError):
                self.web_client.post(route, data={"data": "not-valid-json"})


if __name__ == "__main__":
    unittest.main()
