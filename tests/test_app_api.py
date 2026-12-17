"""Tests for the pywebview bridge (groupmailer.app.Api). No window is opened."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from groupmailer.app import SERVICE_METHODS, Api, index_html
from groupmailer.core.models import ConflictError, ValidationError


@pytest.fixture
def api(service) -> Api:
    return Api(service_factory=lambda: service)


def test_every_service_method_is_exposed(service) -> None:
    for name in SERVICE_METHODS:
        assert callable(getattr(service, name)), name
        assert callable(getattr(Api, name)), name
    for name in ("pick_spreadsheet", "pick_folder", "open_folder"):
        assert callable(getattr(Api, name))


def test_ok_envelope_and_json_serializable(api: Api) -> None:
    created = api.create_group("Spring Volunteers", [{"email": "Ana@Example.org", "firstName": "Ana"}])
    assert created["ok"] is True
    group = created["data"]
    assert group["members"][0]["email"] == "ana@example.org"
    listed = api.list_groups()
    assert listed == {"ok": True, "data": listed["data"]}
    assert listed["data"][0]["memberCount"] == 1
    json.dumps(api.get_status())
    json.dumps(api.preview(group["id"], "Hi", "Hello {{first_name}}"))


def test_app_errors_become_error_envelope(api: Api) -> None:
    group = api.create_group("Board", [])["data"]
    res = api.rename_group(group["id"], "Board 2", group["version"] + 5)
    assert res["error"]["type"] == "ConflictError"
    assert res["error"]["message"]
    res = api.create_group("", [])
    assert res["error"]["type"] == "ValidationError"
    res = api.get_group("nope-123456")
    assert res["error"]["type"] == "NotFoundError"


def test_unexpected_errors_are_generic_and_logged(caplog) -> None:
    class Boom:
        def list_groups(self):
            raise RuntimeError("secret internals at C:\\x")

    api = Api(service_factory=Boom)
    with caplog.at_level("ERROR", logger="groupmailer"):
        res = api.list_groups()
    assert res["error"]["type"] == "UnexpectedError"
    assert "secret" not in res["error"]["message"]
    assert "secret internals" in caplog.text


def test_error_subclasses_keep_their_type() -> None:
    class Fake:
        def list_templates(self):
            raise ConflictError("Changed elsewhere.")

        def list_history(self, limit=50):
            raise ValidationError("Bad limit.")

    api = Api(service_factory=Fake)
    assert api.list_templates() == {"error": {"type": "ConflictError", "message": "Changed elsewhere."}}
    assert api.list_history(5)["error"]["type"] == "ValidationError"


def test_service_startup_failure_is_friendly() -> None:
    def broken():
        raise OSError("disk gone")

    res = Api(service_factory=broken).get_status()
    assert res["error"]["type"] == "StartupError"
    assert "disk" not in res["error"]["message"]


def test_open_folder_missing_path(api: Api, tmp_path: Path) -> None:
    res = api.open_folder(str(tmp_path / "missing"))
    assert res["error"]["type"] == "NotFoundError"


def test_ui_files_exist() -> None:
    index = index_html()
    assert index.is_file()
    for name in ("styles.css", "app.js", "mock-api.js"):
        assert (index.parent / name).is_file()
    html = index.read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html  # works offline


def test_main_browser_preview_and_smoke(capsys, tmp_path: Path, monkeypatch) -> None:
    from groupmailer.__main__ import main

    assert main(["--browser-preview"]) == 0
    assert capsys.readouterr().out.strip().endswith("index.html")

    log = tmp_path / "smoke.log"
    monkeypatch.setenv("GROUPMAILER_SMOKE_LOG", str(log))
    assert main(["--smoke-test"]) == 0
    assert log.read_text(encoding="utf-8").strip() == "ok"
