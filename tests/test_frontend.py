"""Frontend contract and Node.js behavior tests for static/index.html and static/js/index.js."""

import os
import re
import shutil
import subprocess
import unittest

from tests.support import REPO_ROOT, app_module


class TestFrontendContracts(unittest.TestCase):
    """Verify consistency between HTML elements, JS handlers, and Flask routes."""

    @classmethod
    def setUpClass(cls):
        html_path = os.path.join(REPO_ROOT, "static", "index.html")
        js_path = os.path.join(REPO_ROOT, "static", "js", "index.js")
        with open(html_path, "r", encoding="utf-8") as fh:
            cls.html = fh.read()
        with open(js_path, "r", encoding="utf-8") as fh:
            cls.js = fh.read()

    def test_all_ajax_endpoints_in_js_are_registered_in_flask_app(self):
        urls = set(re.findall(r"postAction\(\s*['\"](/[a-zA-Z0-9_-]+)['\"]", self.js))
        self.assertTrue(urls, "Expected AJAX endpoints in static/js/index.js")

        client = app_module.app.test_client()
        for route in sorted(urls):
            # GET to POST-only registered routes returns 405, whereas missing routes return 404.
            resp = client.get(route)
            self.assertNotEqual(
                resp.status_code,
                404,
                f"Frontend calls {route}, which is not registered in app.py",
            )

    def test_all_dom_ids_and_classes_referenced_by_js_exist_in_html(self):
        ids_in_js = set(re.findall(r'(?:getElementById\("|"#)([a-zA-Z0-9_-]+)', self.js))
        classes_in_js = set(re.findall(r'"\.([a-zA-Z0-9_-]+)"', self.js))

        for dom_id in sorted(ids_in_js):
            self.assertIn(f'id="{dom_id}"', self.html)

        for css_class in sorted(classes_in_js):
            self.assertRegex(
                self.html,
                rf'class="[^"]*\b{re.escape(css_class)}\b[^"]*"',
            )

    def test_frontend_js_interactions_via_node(self):
        node_bin = shutil.which("node")
        if node_bin is None:
            self.skipTest("Node.js runtime not available")

        test_script = os.path.join(REPO_ROOT, "tests", "frontend.test.mjs")
        result = subprocess.run(
            [node_bin, "--test", test_script],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            f"Node frontend tests failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
