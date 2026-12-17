from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from groupmailer.core.models import ConflictError, NotFoundError, make_id, slugify
from groupmailer.core.storage import FolderStorage, atomic_write_json


def test_ids_are_slug_plus_six_random_chars() -> None:
    record_id = make_id("Spring Volunteers!")
    assert re.fullmatch(r"spring-volunteers-[a-z0-9]{6}", record_id)
    assert slugify("Café Crew") == "cafe-crew"
    assert slugify("!!!", fallback="group") == "group"


def test_atomic_write_leaves_no_temp_files(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "a.json"
    atomic_write_json(target, {"x": 1})
    atomic_write_json(target, {"x": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"x": 2}
    assert [p.name for p in target.parent.iterdir()] == ["a.json"]


def test_atomic_write_keeps_old_file_when_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "a.json"
    atomic_write_json(target, {"x": 1})

    def broken_replace(src: str, dst: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken_replace)
    with pytest.raises(Exception, match="couldn't save"):
        atomic_write_json(target, {"x": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"x": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_create_get_update_increments_version(storage: FolderStorage) -> None:
    created = storage.create_record("groups", {"name": "Spring volunteers", "members": []})
    assert created["version"] == 1
    assert created["updatedBy"] == "TEST-PC"
    assert created["createdAt"].endswith("Z")
    assert (storage.root / "groups" / f"{created['id']}.json").is_file()

    loaded = storage.get_record("groups", created["id"])
    loaded["name"] = "Renamed"
    saved = storage.update_record("groups", loaded, expected_version=1)
    assert saved["version"] == 2
    assert storage.get_record("groups", created["id"])["name"] == "Renamed"


def test_update_with_stale_version_raises_conflict(storage: FolderStorage) -> None:
    created = storage.create_record("groups", {"name": "Team", "members": []})
    copy_a = storage.get_record("groups", created["id"])
    copy_b = storage.get_record("groups", created["id"])
    storage.update_record("groups", copy_a, expected_version=copy_a["version"])
    copy_b["name"] = "Mine"
    with pytest.raises(ConflictError, match="changed on TEST-PC"):
        storage.update_record("groups", copy_b, expected_version=copy_b["version"])
    assert storage.get_record("groups", created["id"])["name"] == "Team"


def test_missing_record_raises_not_found(storage: FolderStorage) -> None:
    with pytest.raises(NotFoundError):
        storage.get_record("groups", "nope-abc123")
    with pytest.raises(NotFoundError):
        storage.get_record("groups", "../settings")
    with pytest.raises(NotFoundError):
        storage.delete_record("templates", "nope-abc123")


def test_onedrive_conflict_copies_are_reported_not_loaded(storage: FolderStorage) -> None:
    created = storage.create_record("groups", {"name": "Spring volunteers", "members": []})
    folder = storage.root / "groups"
    original = folder / f"{created['id']}.json"
    copy = folder / f"{created['id']}-DESKTOP-ABC.json"
    copy.write_text(original.read_text(encoding="utf-8"), encoding="utf-8")
    renamed = folder / "something-else.json"  # an extra file whose id duplicates another
    renamed.write_text(original.read_text(encoding="utf-8"), encoding="utf-8")
    broken = folder / "half-synced.json"
    broken.write_text("{not json", encoding="utf-8")
    (folder / ".tmp-ignored.json").write_text("{}", encoding="utf-8")
    (folder / "notes.txt").write_text("hello", encoding="utf-8")

    records = storage.list_records("groups")
    assert [r["id"] for r in records] == [created["id"]]
    assert sorted(storage.find_conflicts()) == sorted([str(copy), str(renamed), str(broken)])


def test_sends_newest_first_and_settings(storage: FolderStorage) -> None:
    for sent_at in ("2026-12-01T10:00:00Z", "2026-12-03T10:00:00Z", "2026-12-02T10:00:00Z"):
        send_id = storage.new_send_id(sent_at)
        assert re.fullmatch(r"\d{8}-\d{6}-[a-z0-9]{6}", send_id)
        storage.add_send({"id": send_id, "sentAt": sent_at})
    assert [s["sentAt"][:10] for s in storage.list_sends()] == ["2026-12-03", "2026-12-02", "2026-12-01"]

    assert storage.read_settings() == {}
    storage.write_settings({"signature": "Ana"})
    assert storage.read_settings() == {"signature": "Ana"}


def test_missing_folder_is_empty_not_an_error(tmp_path: Path) -> None:
    storage = FolderStorage(tmp_path / "does-not-exist", actor="X")
    assert not storage.exists()
    assert storage.list_records("groups") == []
    assert storage.list_sends() == []
    assert storage.find_conflicts() == []
