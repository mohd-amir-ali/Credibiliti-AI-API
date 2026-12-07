import pytest
from cryptography.fernet import Fernet


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("CREDIBILITI_DATA_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("CREDIBILITI_STORAGE_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("CREDIBILITI_ORIGIN", raising=False)
