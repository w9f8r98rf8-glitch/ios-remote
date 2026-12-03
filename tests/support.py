"""Shared test helpers and lightweight dependency shims for ios-remote tests."""

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def _install_missing_dependency_stubs():
    """Install minimal stubs for third-party packages not present in the environment."""
    if importlib.util.find_spec("flask") is None and "flask" not in sys.modules:
        sys.modules["flask"] = _build_flask_stub()

    if importlib.util.find_spec("flask_cors") is None and "flask_cors" not in sys.modules:
        cors_mod = types.ModuleType("flask_cors")
        cors_mod.CORS = MagicMock()
        sys.modules["flask_cors"] = cors_mod

    for mod_name in ("wda", "tidevice"):
        if importlib.util.find_spec(mod_name) is None and mod_name not in sys.modules:
            sys.modules[mod_name] = MagicMock()

    if importlib.util.find_spec("logzero") is None and "logzero" not in sys.modules:
        logzero_mod = types.ModuleType("logzero")
        logzero_mod.logger = MagicMock()
        sys.modules["logzero"] = logzero_mod


def _build_flask_stub():
    """Build a minimal stdlib-only Flask shim for environments without Flask installed."""
    flask_mod = types.ModuleType("flask")
    state = {"app": None, "form": {}}

    class _RequestProxy:
        @property
        def form(self):
            return state["form"]

    class _Response:
        def __init__(self, data, status_code=200):
            if isinstance(data, str):
                data = data.encode("utf-8")
            self.data = data
            self.status_code = status_code

        def get_data(self, as_text=False):
            return self.data.decode("utf-8") if as_text else self.data

    class _TestClient:
        def __init__(self, flask_app):
            self._app = flask_app

        def get(self, path):
            return self._app._dispatch("GET", path)

        def post(self, path, data=None):
            return self._app._dispatch("POST", path, data=data)

    class Flask:
        def __init__(self, import_name, template_folder="templates"):
            self.import_name = import_name
            self.template_folder = template_folder
            self.testing = False
            mod = sys.modules.get(import_name)
            mod_file = getattr(mod, "__file__", None)
            self.root_path = (
                os.path.dirname(os.path.abspath(mod_file)) if mod_file else REPO_ROOT
            )
            self._routes = {}

        def route(self, rule, methods=None):
            allowed = list(methods) if methods is not None else ["GET"]

            def decorator(func):
                handlers = self._routes.setdefault(rule, {})
                for method in allowed:
                    handlers[method.upper()] = func
                return func

            return decorator

        def test_client(self):
            return _TestClient(self)

        def _dispatch(self, method, path, data=None):
            handlers = self._routes.get(path)
            if handlers is None:
                return _Response(b"Not Found", 404)
            handler = handlers.get(method.upper())
            if handler is None:
                return _Response(b"Method Not Allowed", 405)

            prev_app = state["app"]
            prev_form = state["form"]
            state["app"] = self
            state["form"] = dict(data) if data is not None else {}
            try:
                result = handler()
            finally:
                state["app"] = prev_app
                state["form"] = prev_form

            if isinstance(result, tuple):
                body, status = result[0], result[1]
                return _Response(body, status)
            return _Response(result, 200)

    def render_template(template_name):
        current_app = state["app"]
        if current_app is None:
            raise RuntimeError("Working outside of application context.")
        template_path = os.path.join(
            current_app.root_path, current_app.template_folder, template_name
        )
        with open(template_path, "r", encoding="utf-8") as fh:
            return fh.read()

    flask_mod.Flask = Flask
    flask_mod.request = _RequestProxy()
    flask_mod.render_template = render_template
    return flask_mod


_install_missing_dependency_stubs()

import app as app_module  # noqa: E402


class BaseAppTestCase(unittest.TestCase):
    """Base test case configuring isolated mock device/client state for app.py."""

    def setUp(self):
        self._orig_testing = app_module.app.testing
        app_module.app.testing = True

        self._temp_dir = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self._temp_dir.name, "screenshot"), exist_ok=True)

        self.mock_device = MagicMock()
        self.mock_client = MagicMock()
        self.mock_client.orientation = "PORTRAIT"

        self._saved_attrs = {}
        overrides = {
            "device": self.mock_device,
            "client": self.mock_client,
            "cmds": {"remote": "tidevice relay {0} 9100"},
            "path": self._temp_dir.name,
        }
        for name, value in overrides.items():
            if hasattr(app_module, name):
                self._saved_attrs[name] = (True, getattr(app_module, name))
            else:
                self._saved_attrs[name] = (False, None)
            setattr(app_module, name, value)

        self.web_client = app_module.app.test_client()

    def tearDown(self):
        app_module.app.testing = self._orig_testing
        for name, (existed, value) in self._saved_attrs.items():
            if existed:
                setattr(app_module, name, value)
            elif hasattr(app_module, name):
                delattr(app_module, name)
        self._temp_dir.cleanup()
