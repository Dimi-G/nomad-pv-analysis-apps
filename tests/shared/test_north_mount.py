"""Finding an upload's folder under the NORTH uploads mount (File Uploader writes there)."""

import os

from hysprint_utils import north


def test_the_uploads_mount_is_found_from_the_working_directory(monkeypatch):
    monkeypatch.setattr(
        os, "getcwd", lambda: "/home/jovyan/uploads/apps-u1/nomad-pv-analysis-apps/apps/X"
    )
    assert north.uploads_mount_dir() == "/home/jovyan/uploads"
    monkeypatch.setattr(os, "getcwd", lambda: "/home/me/code/nomad-pv-analysis-apps/apps/X")
    assert north.uploads_mount_dir() is None


def test_an_upload_folder_is_found_by_its_upload_id(tmp_path):
    (tmp_path / "Batch 7-abcDEF123").mkdir()
    (tmp_path / "other-xyz").mkdir()
    (tmp_path / "file-abcDEF999").write_text("not a folder")
    assert north.find_mounted_upload("abcDEF123", str(tmp_path)) == str(
        tmp_path / "Batch 7-abcDEF123"
    )
    assert north.find_mounted_upload("abcDEF999", str(tmp_path)) is None
    assert north.find_mounted_upload("missing", str(tmp_path)) is None
    assert north.find_mounted_upload("x", str(tmp_path / "nope")) is None
