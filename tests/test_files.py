from pathlib import Path

import pytest

from seu_hpc.files import build_manifest


def test_manifest_excludes_secrets_and_is_deterministic(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('ok')\n")
    (tmp_path / ".env").write_text("SHOULD_NOT_SYNC=1\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("private\n")
    (tmp_path / ".venv" / "lib").mkdir(parents=True)
    (tmp_path / ".venv" / "lib" / "secret.py").write_text("SHOULD_NOT_SYNC = True\n")
    (tmp_path / "src" / "__pycache__").mkdir()
    (tmp_path / "src" / "__pycache__" / "main.pyc").write_bytes(b"binary")
    entries = build_manifest(tmp_path)
    assert [entry.path for entry in entries] == ["src/main.py"]
    assert len(entries[0].sha256) == 64


def test_manifest_rejects_symlink(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("sensitive\n")
    (tmp_path / "link.txt").symlink_to(source)
    with pytest.raises(Exception, match="Symbolic links"):
        build_manifest(tmp_path)
