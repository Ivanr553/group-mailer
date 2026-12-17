from __future__ import annotations

from pathlib import Path

import pytest

from groupmailer.core.service import Service
from groupmailer.core.storage import FolderStorage


@pytest.fixture
def storage(tmp_path: Path) -> FolderStorage:
    return FolderStorage(tmp_path / "GroupMailer", actor="TEST-PC")


@pytest.fixture
def service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Service:
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(var, raising=False)
    return Service(
        data_folder=tmp_path / "GroupMailer",
        config_dir=tmp_path / "config",
        computer_name="TEST-PC",
    )
