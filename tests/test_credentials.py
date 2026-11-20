from pathlib import Path

import pytest

from seu_hpc.credentials import Credentials, credentials_path, load_credentials
from seu_hpc.errors import AuthenticationError


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEU_HPC_USERNAME", "SEU_HPC_PASSWORD", "SEU_HPC_CREDENTIALS_FILE"):
        monkeypatch.delenv(name, raising=False)


def test_environment_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEU_HPC_USERNAME", "test-user")
    monkeypatch.setenv("SEU_HPC_PASSWORD", "secret")
    assert load_credentials() == Credentials("test-user", "secret")


def test_partial_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEU_HPC_USERNAME", "test-user")
    with pytest.raises(AuthenticationError) as error:
        load_credentials()
    assert error.value.code == "credentials_incomplete"


def test_missing_file_returns_none(tmp_path: Path) -> None:
    assert load_credentials(tmp_path / "missing") is None


def test_file_must_be_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "credentials"
    path.write_text("username=test-user\npassword=secret\n", encoding="utf-8")
    path.chmod(0o644)

    with pytest.raises(AuthenticationError) as error:
        load_credentials(path)

    assert error.value.code == "credentials_insecure"
    path.chmod(0o600)
    assert load_credentials(path) == Credentials("test-user", "secret")


def test_file_requires_both_fields(tmp_path: Path) -> None:
    path = tmp_path / "credentials"
    path.write_text("username=test-user\n", encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(AuthenticationError) as error:
        load_credentials(path)

    assert error.value.code == "credentials_incomplete"


def test_password_is_hidden_from_repr() -> None:
    assert "super-secret" not in repr(Credentials("test-user", "super-secret"))


def test_credentials_path_can_be_overridden(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SEU_HPC_CREDENTIALS_FILE", str(tmp_path / "custom"))
    assert credentials_path() == tmp_path / "custom"
